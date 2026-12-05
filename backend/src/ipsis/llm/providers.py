"""LLM providers accepted in `IPSIS_LLM_PROVEDOR`. The model and the prices come from the
environment; here is only what changes from one provider to another (address, key and API
features)."""

import unicodedata
from dataclasses import dataclass

from ipsis.llm.client import AnthropicClient, Meter, TextModel


@dataclass(frozen=True, slots=True)
class Provider:
    id: str
    name: str  # shown in the privacy notice (RN-702)
    key_env: str  # environment variable with the API key (only in .env)
    aliases: tuple[str, ...] = ()
    # API compatible with OpenAI's (Chat Completions); None = the Anthropic SDK.
    base_url: str | None = None
    openai_compatible: bool = False
    strict_schema: bool = False  # structured output with the JSON schema enforced by the API
    accepts_effort: bool = False  # `reasoning_effort`
    max_tokens_param: str = "max_completion_tokens"


PROVIDERS: dict[str, Provider] = {
    "anthropic": Provider("anthropic", "Anthropic", "ANTHROPIC_API_KEY", ("claude",)),
    "openai": Provider(
        "openai",
        "OpenAI",
        "OPENAI_API_KEY",
        openai_compatible=True,
        strict_schema=True,
        accepts_effort=True,
    ),
    # Kimi, by Moonshot AI: an API compatible with OpenAI's, with JSON only in object mode.
    "kimi": Provider(
        "kimi",
        "Kimi (Moonshot AI)",
        "MOONSHOT_API_KEY",
        ("moonshot", "moonshot ai", "kimi (moonshot ai)"),
        base_url="https://api.moonshot.ai/v1",
        openai_compatible=True,
        max_tokens_param="max_tokens",
    ),
}


def _key(name: str) -> str:
    unaccented = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(unaccented.lower().split())


def provider(name: str) -> Provider:
    """The provider by the name written in the environment (ignoring case and spaces)."""
    k = _key(name)
    for p in PROVIDERS.values():
        if k == p.id or k == _key(p.name) or k in p.aliases:
            return p
    accepted = ", ".join(p.name for p in PROVIDERS.values())
    raise KeyError(f"provedor de LLM desconhecido: {name!r} (aceitos: {accepted})")


def create_client(
    provider_name: str,
    model: str,
    effort: str,
    meter: Meter,
    *,
    base_url: str | None = None,
) -> TextModel:
    """The provider's client. `base_url` changes the API address (e.g. Moonshot's in China)."""
    p = provider(provider_name)
    if not p.openai_compatible:
        return AnthropicClient(model=model, effort=effort, meter=meter)
    from ipsis.llm.openai_compatible import OpenAICompatibleClient

    return OpenAICompatibleClient(p, model=model, effort=effort, meter=meter, base_url=base_url)
