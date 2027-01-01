"""LLM providers besides Anthropic: OpenAI and Kimi (Moonshot AI), through the OpenAI-compatible
API. Only `llm/` talks to the provider; the citation state never comes from the LLM (RN-401).
The cost of each call goes to the meter (RN-706)."""

import sys
from collections.abc import Iterator
from types import SimpleNamespace as NS
from typing import Any

import pytest

from ipsis.environment import InvalidConfiguration, load_environment
from ipsis.llm import IncompleteResponse, ModelRefusal, Usage
from ipsis.llm.openai_compatible import OpenAICompatibleClient
from ipsis.llm.providers import PROVIDERS, create_client, provider

SCHEMA = {
    "type": "object",
    "properties": {"x": {"type": "string"}},
    "required": ["x"],
    "additionalProperties": False,
}


def _usage(input_: int, output: int) -> NS:
    return NS(prompt_tokens=input_, completion_tokens=output)


def _piece(text: str | None = None, *, end: str | None = None, refusal: str | None = None) -> NS:
    delta = NS(content=text, refusal=refusal)
    return NS(choices=[NS(delta=delta, finish_reason=end)], usage=None)


class _FakeSdk:
    def __init__(self, response: Any) -> None:
        self.requests: list[dict[str, Any]] = []
        self.response = response
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw: Any) -> Any:
        self.requests.append(kw)
        return self.response


def _client(
    response: Any, provider_id: str = "openai", effort: str = ""
) -> tuple[OpenAICompatibleClient, _FakeSdk, list[tuple[str, Usage]]]:
    sdk = _FakeSdk(response)
    measurements: list[tuple[str, Usage]] = []
    c = OpenAICompatibleClient(
        PROVIDERS[provider_id],
        model="modelo-x",
        effort=effort,
        meter=lambda m, u: measurements.append((m, u)),
        sdk=sdk,
    )
    return c, sdk, measurements


def _stream(*pieces: NS, usage: NS | None = None) -> Iterator[NS]:
    yield from pieces
    if usage is not None:
        yield NS(choices=[], usage=usage)


def test_rn706_openai_streaming_returns_the_text_and_measures_usage() -> None:
    c, sdk, measurements = _client(
        _stream(_piece("Olá"), _piece(", mundo"), _piece(end="stop"), usage=_usage(10, 4))
    )
    assert "".join(c.generate("sistema", [("user", "pergunta")])) == "Olá, mundo"
    assert measurements == [("modelo-x", Usage(10, 4))]
    request = sdk.requests[0]
    assert request["stream"] is True and request["stream_options"] == {"include_usage": True}
    assert request["messages"][0] == {"role": "system", "content": "sistema"}
    assert "max_completion_tokens" in request and "reasoning_effort" not in request


def test_openai_effort_sent_only_when_configured() -> None:
    c, sdk, _ = _client(_stream(_piece("a", end="stop"), usage=_usage(1, 1)), effort="low")
    list(c.generate("s", [("user", "p")]))
    assert sdk.requests[0]["reasoning_effort"] == "low"


def test_kimi_uses_the_moonshot_address_and_limit() -> None:
    kimi = PROVIDERS["kimi"]
    assert kimi.base_url and "moonshot" in kimi.base_url
    c, sdk, _ = _client(_stream(_piece("a", end="stop"), usage=_usage(1, 1)), "kimi", effort="low")
    list(c.generate("s", [("user", "p")]))
    assert "max_tokens" in sdk.requests[0] and "reasoning_effort" not in sdk.requests[0]


@pytest.mark.parametrize(
    ("pieces", "error"),
    [
        ((_piece(refusal="não posso"),), ModelRefusal),
        ((_piece("a"), _piece(end="content_filter")), ModelRefusal),
        ((_piece("a"), _piece(end="length")), IncompleteResponse),
    ],
)
def test_refusal_and_truncation_become_the_client_errors(
    pieces: tuple[NS, ...], error: type
) -> None:
    c, _, measurements = _client(_stream(*pieces, usage=_usage(5, 5)))
    with pytest.raises(error):
        list(c.generate("s", [("user", "p")]))
    assert measurements == [("modelo-x", Usage(5, 5))]  # usage is measured even on error


def test_rn706_interrupted_stream_counts_the_worst_case() -> None:
    """Without the final usage (the user closed the page), it counts the input estimated upward (one
    token per character) and the maximum output."""
    c, _, measurements = _client(_stream(_piece("a"), _piece("b")))
    g = c.generate("sis", [("user", "pergunta")])
    next(g)
    g.close()
    ((model, usage),) = measurements
    assert model == "modelo-x" and usage.input >= len("sis") + len("pergunta")
    assert usage.output == c.max_generation_tokens


def _complete(text: str | None, end: str = "stop", refusal: str | None = None) -> NS:
    message = NS(content=text, refusal=refusal)
    return NS(choices=[NS(message=message, finish_reason=end)], usage=_usage(7, 3))


def test_openai_json_with_strict_schema() -> None:
    c, sdk, measurements = _client(_complete('{"x": "y"}'))
    assert c.generate_json("s", "t", SCHEMA) == {"x": "y"}
    fmt = sdk.requests[0]["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"] == SCHEMA
    assert measurements == [("modelo-x", Usage(7, 3))]


def test_kimi_json_in_object_mode_with_the_schema_in_the_system() -> None:
    """Plain JSON mode does not guarantee the schema: the caller validates the answer (extractor and
    judge use strict pydantic; out of format, the span is ignored, RN-208)."""
    c, sdk, _ = _client(_complete('{"x": "y"}'), "kimi")
    assert c.generate_json("s", "t", SCHEMA) == {"x": "y"}
    request = sdk.requests[0]
    assert request["response_format"] == {"type": "json_object"}
    assert '"required": ["x"]' in request["messages"][0]["content"]


def test_json_refused_or_truncated() -> None:
    with pytest.raises(ModelRefusal):
        _client(_complete(None, refusal="não"))[0].generate_json("s", "t", SCHEMA)
    with pytest.raises(IncompleteResponse):
        _client(_complete('{"x"', end="length"))[0].generate_json("s", "t", SCHEMA)


@pytest.mark.parametrize(
    ("name", "id_"),
    [("Anthropic", "anthropic"), ("OpenAI", "openai"), ("kimi", "kimi"), ("Moonshot AI", "kimi")],
)
def test_provider_by_the_environment_name(name: str, id_: str) -> None:
    assert provider(name).id == id_


def test_unknown_provider_does_not_start() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "Outro"})


def test_outside_anthropic_the_model_is_required_and_the_effort_optional() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "OpenAI"})
    a = load_environment({"IPSIS_LLM_PROVEDOR": "Kimi", "IPSIS_LLM_MODELO": "modelo-k"})
    assert a.llm_model == a.llm_extraction_model == "modelo-k"
    assert a.llm_effort == a.llm_extraction_effort == ""
    assert a.llm_provider == "Kimi (Moonshot AI)"  # RN-702: the name shown in the notice


def test_create_client_picks_the_provider_class() -> None:
    from ipsis.llm import AnthropicClient

    def meter(m: str, u: Usage) -> None:
        return None

    assert isinstance(create_client("Anthropic", "m", "low", meter), AnthropicClient)
    c = create_client("OpenAI", "m", "", meter)
    assert isinstance(c, OpenAICompatibleClient) and c.provider.id == "openai"


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("provider_id", "key_env"), [("openai", "OPENAI_API_KEY"), ("kimi", "MOONSHOT_API_KEY")]
)
def test_each_provider_gets_only_its_own_key(
    provider_id: str, key_env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLAUDE.md: "the provider key: ANTHROPIC_API_KEY, OPENAI_API_KEY or MOONSHOT_API_KEY", and
    secrets are the provider's own. With the wrong variable, one provider's key would be sent
    to another. Dummy keys and a fake SDK."""
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-OPENAI_API_KEY")
    monkeypatch.setenv("MOONSHOT_API_KEY", "dummy-MOONSHOT_API_KEY")
    built: list[dict[str, Any]] = []
    monkeypatch.setitem(sys.modules, "openai", NS(OpenAI=lambda **kw: built.append(kw) or NS()))
    client = create_client(provider_id, "m", "", lambda m, u: None)
    assert isinstance(client, OpenAICompatibleClient)
    assert client.sdk is not None
    assert [kw["api_key"] for kw in built] == [f"dummy-{key_env}"]


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (_complete(None, refusal="não"), ModelRefusal),
        (_complete('{"x"', end="length"), IncompleteResponse),
    ],
)
def test_rn706_refused_or_truncated_json_is_still_metered(response: NS, error: type) -> None:
    """RN-706: the cap counts what is spent, and a refused or cut answer is billed."""
    c, _, measurements = _client(response)
    with pytest.raises(error):
        c.generate_json("s", "t", SCHEMA)
    assert measurements == [("modelo-x", Usage(7, 3))]
