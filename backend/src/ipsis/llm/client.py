"""Client of the LLM provider (Anthropic, through the official SDK).

The model and the effort come from the environment (`ipsis.environment`). Every call reports its
token usage to the `meter`, which feeds the cost ceiling (RN-706). No text goes to the log
(RN-701).
"""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Role = Literal["user", "assistant"]
Message = tuple[Role, str]

MAX_GENERATION_TOKENS = 64_000  # with streaming, the high limit causes no timeout
MAX_JSON_TOKENS = 16_000
TIMEOUT_S = 120.0

# Models that accept `fallbacks: "default"` (a refusal retried on another model by the server).
_WITH_FALLBACK = frozenset(
    {
        "claude-fable-5-2",
        "claude-fable-5-1",
        "claude-opus-5-5",
        "claude-opus-5",
        "claude-sonnet-5-5",
    }
)
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ModelRefusal(RuntimeError):
    """The provider refused the request (`stop_reason: refusal`)."""


class IncompleteResponse(RuntimeError):
    """The response was cut by the token limit."""


@dataclass(frozen=True, slots=True)
class Usage:
    input: int
    output: int
    cache_read: int = 0
    cache_write: int = 0


@dataclass(frozen=True, slots=True)
class Prices:
    """Price in dollars per million tokens (RN-706)."""

    input_usd_mtok: float
    output_usd_mtok: float

    def cost(self, usage: Usage) -> float:
        """No price of its own for the cache: a read counts as input (the real price is lower)
        and a write at 125% of the input. It errs upwards, the safe side of the ceiling."""
        input_tokens = usage.input + usage.cache_read + 1.25 * usage.cache_write
        return (
            input_tokens * self.input_usd_mtok + usage.output * self.output_usd_mtok
        ) / 1_000_000


Meter = Callable[[str, Usage], None]


class TextModel(Protocol):
    """What the RAG and the extractor use of the LLM."""

    def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        """The answer in pieces (streaming)."""
        ...

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        """An answer in JSON that follows `schema` (structured output), already decoded."""
        ...


def _usage(u: Any) -> Usage:
    return Usage(
        int(u.input_tokens or 0),
        int(u.output_tokens or 0),
        int(getattr(u, "cache_read_input_tokens", 0) or 0),
        int(getattr(u, "cache_creation_input_tokens", 0) or 0),
    )


class AnthropicClient:
    """`TextModel` over the Anthropic SDK. `sdk` is passed only in tests."""

    def __init__(
        self,
        *,
        model: str,
        effort: str,
        meter: Meter,
        sdk: Any = None,
    ) -> None:
        self.model = model
        self.effort = effort
        self._meter = meter
        self._sdk = sdk

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            import anthropic  # only here: `llm/` is the single point of access to the provider

            self._sdk = anthropic.Anthropic(timeout=TIMEOUT_S, max_retries=2)
        return self._sdk

    def _measure(self, message: Any) -> None:
        self._meter(self.model, _usage(message.usage))
        if message.stop_reason == "refusal":
            raise ModelRefusal
        if message.stop_reason == "max_tokens":
            raise IncompleteResponse

    def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        """Streaming. RN-706: if the answer is interrupted after the first piece (the user closed
        the page, the connection dropped), the real usage never arrives, so the worst case of
        output is counted. Before the first piece, the partial usage the stream reported."""
        extra: dict[str, Any] = {}
        if self.model in _WITH_FALLBACK:
            extra = {"betas": [_FALLBACK_BETA], "fallbacks": "default"}
        with self.sdk.beta.messages.stream(
            model=self.model,
            max_tokens=MAX_GENERATION_TOKENS,
            system=system,
            messages=[{"role": r, "content": t} for r, t in messages],
            output_config={"effort": self.effort},
            **extra,
        ) as stream:
            received = measured = False
            try:
                for piece in stream.text_stream:
                    received = True
                    yield piece
                final = stream.get_final_message()
                measured = True
                self._measure(final)
            finally:
                if not measured:
                    self._measure_interrupted(stream, received)

    def _measure_interrupted(self, stream: Any, received: bool) -> None:
        try:
            partial = _usage(stream.current_message_snapshot.usage)
        except Exception:
            partial = Usage(0, 0)
        if received:
            partial = Usage(
                partial.input, MAX_GENERATION_TOKENS, partial.cache_read, partial.cache_write
            )
        if partial != Usage(0, 0):
            self._meter(self.model, partial)

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        response = self.sdk.messages.create(
            model=self.model,
            max_tokens=MAX_JSON_TOKENS,
            system=system,
            messages=[{"role": "user", "content": text}],
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        self._measure(response)
        block = next(b for b in response.content if b.type == "text")
        return json.loads(block.text)
