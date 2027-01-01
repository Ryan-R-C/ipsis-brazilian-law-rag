"""`ipsis.llm`: provider client, LLM extractor (RN-201, RN-208) and usage (RN-706).

The provider SDK is replaced by a fake client; no test reaches the network.
"""

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest

from ipsis.citations.extraction import LLMCitation, extract_citations
from ipsis.llm import AnthropicClient, LLMExtractor, ModelRefusal, Prices, Usage
from ipsis.llm.client import MAX_GENERATION_TOKENS, IncompleteResponse


def _usage(input_: int = 100, output: int = 50) -> SimpleNamespace:
    return SimpleNamespace(
        input_tokens=input_,
        output_tokens=output,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
    )


@dataclass
class _FakeStream:
    parts: list[str]
    stop: str = "end_turn"
    requests: list[dict[str, Any]] = field(default_factory=list)
    error: Exception | None = None

    def __enter__(self) -> "_FakeStream":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    @property
    def text_stream(self) -> Iterator[str]:
        if self.error is not None:
            raise self.error
        yield from self.parts

    @property
    def current_message_snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(usage=_usage(100, 1))

    def get_final_message(self) -> SimpleNamespace:
        return SimpleNamespace(stop_reason=self.stop, usage=_usage(), model="m")


class _FakeSdk:
    def __init__(
        self, parts: list[str] | None = None, stop: str = "end_turn", json_: str = ""
    ) -> None:
        self.requests: list[dict[str, Any]] = []
        fake_stream = _FakeStream(parts or [], stop)
        self.fake_stream = fake_stream

        def stream(**kw: Any) -> _FakeStream:
            self.requests.append(kw)
            return fake_stream

        def create(**kw: Any) -> SimpleNamespace:
            self.requests.append(kw)
            block = SimpleNamespace(type="text", text=json_)
            return SimpleNamespace(content=[block], stop_reason=stop, usage=_usage(), model="m")

        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))
        self.messages = SimpleNamespace(create=create)


def _client(sdk: _FakeSdk, usages: list[tuple[str, Usage]]) -> AnthropicClient:
    return AnthropicClient(
        model="modelo-x", effort="medium", meter=lambda m, u: usages.append((m, u)), sdk=sdk
    )


def test_generate_returns_the_chunks_and_records_usage() -> None:
    usages: list[tuple[str, Usage]] = []
    sdk = _FakeSdk(["Olá, ", "mundo."])
    parts = list(_client(sdk, usages).generate("sistema", [("user", "pergunta")]))
    assert parts == ["Olá, ", "mundo."]
    assert usages == [("modelo-x", Usage(100, 50))]
    (request,) = sdk.requests
    assert request["model"] == "modelo-x" and request["system"] == "sistema"
    assert request["messages"] == [{"role": "user", "content": "pergunta"}]
    assert request["output_config"] == {"effort": "medium"}


def test_generate_model_refusal_becomes_error_and_records_usage() -> None:
    usages: list[tuple[str, Usage]] = []
    with pytest.raises(ModelRefusal):
        list(_client(_FakeSdk(["x"], stop="refusal"), usages).generate("s", [("user", "p")]))
    assert len(usages) == 1


def test_rn706_interrupted_answer_records_conservative_estimate() -> None:
    """The user closed the tab mid-stream: the real usage never arrives, so it counts the worst
    output case (the token limit), which is the safe side of the cap."""
    usages: list[tuple[str, Usage]] = []
    g = _client(_FakeSdk(["a", "b", "c"]), usages).generate("s", [("user", "p")])
    assert next(g) == "a"
    g.close()
    assert usages == [("modelo-x", Usage(100, MAX_GENERATION_TOKENS))]


def test_rn706_error_before_the_first_chunk_records_partial_usage() -> None:
    usages: list[tuple[str, Usage]] = []
    sdk = _FakeSdk(["a"])
    sdk.fake_stream.error = RuntimeError("conexão caiu")
    with pytest.raises(RuntimeError):
        list(_client(sdk, usages).generate("s", [("user", "p")]))
    assert usages == [("modelo-x", Usage(100, 1))]


def test_generate_truncated_answer_becomes_error() -> None:
    with pytest.raises(IncompleteResponse):
        list(_client(_FakeSdk(["x"], stop="max_tokens"), []).generate("s", [("user", "p")]))


def test_prices_per_million_tokens() -> None:
    p = Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)
    assert p.cost(Usage(1_000_000, 0)) == pytest.approx(4.0)
    assert p.cost(Usage(0, 500_000)) == pytest.approx(10.0)
    # No own price for the cache: reading counts as input (the real price is lower) and
    # writing at 125% of the input (a conservative estimate for the cap, RN-706).
    assert p.cost(Usage(0, 0, cache_read=1_000_000, cache_write=1_000_000)) == pytest.approx(
        4.0 + 5.0
    )


def _json(citations: list[dict[str, object]]) -> str:
    return json.dumps({"citacoes": citations})


def test_rn201_llm_extractor_valid_answer_becomes_citation() -> None:
    sentence = "Conforme o primeiro artigo do CC, vale a regra."
    item = {
        "trecho": "primeiro artigo do CC",
        "diploma_escrito": "CC",
        "dispositivo_escrito": "art. 1",
        "texto_citado": None,
    }
    sdk = _FakeSdk(json_=_json([item]))
    extractor = LLMExtractor(_client(sdk, []))
    assert extractor.extract(sentence) == [
        LLMCitation("primeiro artigo do CC", "CC", "art. 1", None)
    ]
    (request,) = sdk.requests
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["messages"] == [{"role": "user", "content": sentence}]


@pytest.mark.parametrize(
    "response",
    [
        "não é json",
        json.dumps({"outra": []}),
        _json([{"trecho": "x"}]),  # missing fields
        _json(
            [
                {
                    "trecho": 1,
                    "diploma_escrito": None,
                    "dispositivo_escrito": None,
                    "texto_citado": None,
                }
            ]
        ),
    ],
)
def test_rn208_malformed_answer_ignores_the_span(
    response: str, caplog: pytest.LogCaptureFixture
) -> None:
    extractor = LLMExtractor(_client(_FakeSdk(json_=response), []))
    text = "Regra antes. Conforme o primeiro artigo do CC, vale a regra sigilosa. Fim."
    with caplog.at_level(logging.WARNING):
        r = extract_citations(text, llm_extractor=extractor)
    assert r.llm_failures == 1
    assert [c.span for c in r.citations] == ["CC"]  # the generic one by rule stays
    assert "sigilosa" not in caplog.text  # RN-701


def test_rn208_model_refusal_in_extraction_ignores_the_span() -> None:
    sdk = _FakeSdk(json_=_json([]), stop="refusal")
    r = extract_citations(
        "Conforme o primeiro artigo do CC, vale.", llm_extractor=LLMExtractor(_client(sdk, []))
    )
    assert r.llm_failures == 1


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


def test_rn706_cache_tokens_are_metered() -> None:
    """RN-706: the cap counts what is spent, and cache reads and writes are billed."""
    usages: list[tuple[str, Usage]] = []
    sdk = _FakeSdk(json_=_json([]))
    sdk.messages = SimpleNamespace(
        create=lambda **_: SimpleNamespace(
            content=[SimpleNamespace(type="text", text=_json([]))],
            stop_reason="end_turn",
            usage=SimpleNamespace(
                input_tokens=100,
                output_tokens=50,
                cache_read_input_tokens=7,
                cache_creation_input_tokens=11,
            ),
        )
    )
    _client(sdk, usages).generate_json("s", "t", {})
    assert usages == [("modelo-x", Usage(100, 50, cache_read=7, cache_write=11))]
