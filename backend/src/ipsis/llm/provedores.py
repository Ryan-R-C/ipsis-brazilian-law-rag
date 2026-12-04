"""Provedores de LLM aceitos em `IPSIS_LLM_PROVEDOR`. O modelo e os preços vêm do ambiente; aqui
fica só o que muda de um provedor para outro (endereço, chave e recursos da API)."""

import unicodedata
from dataclasses import dataclass

from ipsis.llm.cliente import ClienteAnthropic, Medidor, ModeloDeTexto


@dataclass(frozen=True, slots=True)
class Provedor:
    id: str
    nome: str  # mostrado no aviso de privacidade (RN-702)
    chave_env: str  # variável de ambiente com a chave da API (só no .env)
    apelidos: tuple[str, ...] = ()
    # API compatível com a da OpenAI (Chat Completions); None = SDK da Anthropic.
    base_url: str | None = None
    compativel_openai: bool = False
    esquema_estrito: bool = False  # saída estruturada com o esquema JSON garantido pela API
    aceita_esforco: bool = False  # `reasoning_effort`
    param_max_tokens: str = "max_completion_tokens"


PROVEDORES: dict[str, Provedor] = {
    "anthropic": Provedor("anthropic", "Anthropic", "ANTHROPIC_API_KEY", ("claude",)),
    "openai": Provedor(
        "openai",
        "OpenAI",
        "OPENAI_API_KEY",
        compativel_openai=True,
        esquema_estrito=True,
        aceita_esforco=True,
    ),
    # Kimi, da Moonshot AI: API compatível com a da OpenAI, com JSON só em modo objeto.
    "kimi": Provedor(
        "kimi",
        "Kimi (Moonshot AI)",
        "MOONSHOT_API_KEY",
        ("moonshot", "moonshot ai", "kimi (moonshot ai)"),
        base_url="https://api.moonshot.ai/v1",
        compativel_openai=True,
        param_max_tokens="max_tokens",
    ),
}


def _chave(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def provedor(nome: str) -> Provedor:
    """O provedor pelo nome escrito no ambiente (sem diferença de maiúsculas e espaços)."""
    k = _chave(nome)
    for p in PROVEDORES.values():
        if k == p.id or k == _chave(p.nome) or k in p.apelidos:
            return p
    aceitos = ", ".join(p.nome for p in PROVEDORES.values())
    raise KeyError(f"provedor de LLM desconhecido: {nome!r} (aceitos: {aceitos})")


def criar_cliente(
    nome_provedor: str,
    modelo: str,
    esforco: str,
    medidor: Medidor,
    *,
    base_url: str | None = None,
) -> ModeloDeTexto:
    """O cliente do provedor. `base_url` troca o endereço da API (ex.: o da Moonshot na China)."""
    p = provedor(nome_provedor)
    if not p.compativel_openai:
        return ClienteAnthropic(modelo=modelo, esforco=esforco, medidor=medidor)
    from ipsis.llm.compativel_openai import ClienteCompativelOpenAI

    return ClienteCompativelOpenAI(
        p, modelo=modelo, esforco=esforco, medidor=medidor, base_url=base_url
    )
