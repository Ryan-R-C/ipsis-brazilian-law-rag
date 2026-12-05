"""Client for providers with an API compatible with OpenAI's (Chat Completions): OpenAI and Kimi.

The model and the effort come from the environment. Every call reports its token usage to the
`meter`, which feeds the cost ceiling (RN-706). No text goes to the log (RN-701).
"""

import json
from collections.abc import Iterator, Sequence
from typing import Any

from ipsis.llm.client import (
    MAX_GENERATION_TOKENS,
    MAX_JSON_TOKENS,
    TIMEOUT_S,
    IncompleteResponse,
    Message,
    Meter,
    ModelRefusal,
    Usage,
)
from ipsis.llm.providers import Provider

_REFUSAL = {"content_filter"}
_CUT = {"length"}


def _usage(u: Any) -> Usage:
    return Usage(
        int(getattr(u, "prompt_tokens", 0) or 0), int(getattr(u, "completion_tokens", 0) or 0)
    )


class OpenAICompatibleClient:
    """`TextModel` over the OpenAI SDK. `sdk` is passed only in tests."""

    def __init__(
        self,
        provider: Provider,
        *,
        model: str,
        effort: str,
        meter: Meter,
        base_url: str | None = None,
        sdk: Any = None,
        max_generation_tokens: int = MAX_GENERATION_TOKENS,
    ) -> None:
        self.provider = provider
        self.model = model
        self.effort = effort
        self.max_generation_tokens = max_generation_tokens
        self._meter = meter
        self._base_url = base_url or provider.base_url
        self._sdk = sdk

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            import os

            import openai  # only here: `llm/` is the single point of access to the provider

            self._sdk = openai.OpenAI(
                api_key=os.environ.get(self.provider.key_env),
                base_url=self._base_url,
                timeout=TIMEOUT_S,
                max_retries=2,
            )
        return self._sdk

    def _params(self, max_tokens: int) -> dict[str, Any]:
        p: dict[str, Any] = {"model": self.model, self.provider.max_tokens_param: max_tokens}
        if self.effort and self.provider.accepts_effort:
            p["reasoning_effort"] = self.effort
        return p

    @staticmethod
    def _check_finish(finish: str | None, refusal: str | None) -> None:
        if refusal or finish in _REFUSAL:
            raise ModelRefusal
        if finish in _CUT:
            raise IncompleteResponse

    def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        """Streaming. RN-706: the usage arrives only in the stream's last piece. If the answer is
        interrupted before it (the user closed the page, the connection dropped), the worst case
        is counted: the input at one token per character and, if anything arrived, the maximum
        output."""
        msgs = [{"role": "system", "content": system}] + [
            {"role": r, "content": t} for r, t in messages
        ]
        stream = self.sdk.chat.completions.create(
            messages=msgs,
            stream=True,
            stream_options={"include_usage": True},
            **self._params(self.max_generation_tokens),
        )
        received = False
        usage: Usage | None = None
        finish: str | None = None
        refusal: str | None = None
        try:
            for piece in stream:
                if getattr(piece, "usage", None) is not None:
                    usage = _usage(piece.usage)
                for choice in piece.choices or ():
                    delta = choice.delta
                    if getattr(delta, "refusal", None):
                        refusal = delta.refusal
                    if getattr(delta, "content", None):
                        received = True
                        yield delta.content
                    if choice.finish_reason:
                        finish = choice.finish_reason
        finally:
            if usage is None:
                input_chars = sum(len(m["content"]) for m in msgs)
                output = self.max_generation_tokens if received else 0
                self._meter(self.model, Usage(input_chars, output))
            else:
                self._meter(self.model, usage)
        self._check_finish(finish, refusal)

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        if self.provider.strict_schema:
            response_format: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {"name": "resposta", "schema": schema, "strict": True},
            }
        else:
            # Object mode: the schema goes in the system prompt, and the caller validates the
            # answer.
            response_format = {"type": "json_object"}
            system = (
                f"{system}\n\nResponda só com um objeto JSON que siga este esquema:\n"
                f"{json.dumps(schema, ensure_ascii=False)}"
            )
        response = self.sdk.chat.completions.create(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
            response_format=response_format,
            **self._params(MAX_JSON_TOKENS),
        )
        self._meter(self.model, _usage(response.usage))
        choice = response.choices[0]
        self._check_finish(choice.finish_reason, getattr(choice.message, "refusal", None))
        return json.loads(choice.message.content or "")
