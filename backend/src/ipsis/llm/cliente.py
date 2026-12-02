"""Cliente do provedor de LLM (Anthropic, pelo SDK oficial).

O modelo e o esforço vêm do ambiente (`ipsis.api.ambiente`). Cada chamada informa o uso de
tokens ao `medidor`, que alimenta o teto de custo (RN-706). Nenhum texto vai para log (RN-701).
"""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Papel = Literal["user", "assistant"]
Mensagem = tuple[Papel, str]

MAX_TOKENS_GERACAO = 64_000  # com streaming, o limite alto não causa timeout
MAX_TOKENS_JSON = 16_000
TIMEOUT_S = 120.0

# Modelos que aceitam `fallbacks: "default"` (recusa refeita em outro modelo, pelo servidor).
_COM_FALLBACK = frozenset(
    {
        "claude-fable-5-2",
        "claude-fable-5-1",
        "claude-opus-5-5",
        "claude-opus-5",
        "claude-sonnet-5-5",
    }
)
_BETA_FALLBACK = "server-side-fallback-2026-07-01"


class RecusaDoModelo(RuntimeError):
    """O provedor recusou a requisição (`stop_reason: refusal`)."""


class RespostaIncompleta(RuntimeError):
    """A resposta foi cortada pelo limite de tokens."""


@dataclass(frozen=True, slots=True)
class Uso:
    entrada: int
    saida: int
    cache_leitura: int = 0
    cache_escrita: int = 0


@dataclass(frozen=True, slots=True)
class Precos:
    """Preço em dólares por milhão de tokens (RN-706)."""

    entrada_usd_mtok: float
    saida_usd_mtok: float

    def custo(self, uso: Uso) -> float:
        """Sem preço próprio para o cache: a leitura conta como entrada (o real é menor) e a
        escrita a 125% da entrada. Erra para cima, que é o lado seguro do teto."""
        entrada = uso.entrada + uso.cache_leitura + 1.25 * uso.cache_escrita
        return (entrada * self.entrada_usd_mtok + uso.saida * self.saida_usd_mtok) / 1_000_000


Medidor = Callable[[str, Uso], None]


class ModeloDeTexto(Protocol):
    """O que o RAG e o extrator usam do LLM."""

    def gerar(self, sistema: str, mensagens: Sequence[Mensagem]) -> Iterator[str]:
        """Resposta em pedaços (streaming)."""
        ...

    def gerar_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        """Resposta em JSON que segue `esquema` (saída estruturada), já decodificada."""
        ...


def _uso(u: Any) -> Uso:
    return Uso(
        int(u.input_tokens or 0),
        int(u.output_tokens or 0),
        int(getattr(u, "cache_read_input_tokens", 0) or 0),
        int(getattr(u, "cache_creation_input_tokens", 0) or 0),
    )


class ClienteAnthropic:
    """`ModeloDeTexto` sobre o SDK da Anthropic. `sdk` só é passado nos testes."""

    def __init__(
        self,
        *,
        modelo: str,
        esforco: str,
        medidor: Medidor,
        sdk: Any = None,
    ) -> None:
        self.modelo = modelo
        self.esforco = esforco
        self._medidor = medidor
        self._sdk = sdk

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            import anthropic  # só aqui: `llm/` é o único ponto de acesso ao provedor

            self._sdk = anthropic.Anthropic(timeout=TIMEOUT_S, max_retries=2)
        return self._sdk

    def _medir(self, mensagem: Any) -> None:
        self._medidor(self.modelo, _uso(mensagem.usage))
        if mensagem.stop_reason == "refusal":
            raise RecusaDoModelo
        if mensagem.stop_reason == "max_tokens":
            raise RespostaIncompleta

    def gerar(self, sistema: str, mensagens: Sequence[Mensagem]) -> Iterator[str]:
        """Streaming. RN-706: se a resposta for interrompida depois do primeiro pedaço (o
        usuário fechou a página, a conexão caiu), o uso real não chega; conta o pior caso de
        saída. Antes do primeiro pedaço, conta o uso parcial que o fluxo informou."""
        extra: dict[str, Any] = {}
        if self.modelo in _COM_FALLBACK:
            extra = {"betas": [_BETA_FALLBACK], "fallbacks": "default"}
        with self.sdk.beta.messages.stream(
            model=self.modelo,
            max_tokens=MAX_TOKENS_GERACAO,
            system=sistema,
            messages=[{"role": p, "content": t} for p, t in mensagens],
            output_config={"effort": self.esforco},
            **extra,
        ) as fluxo:
            recebeu = medido = False
            try:
                for pedaco in fluxo.text_stream:
                    recebeu = True
                    yield pedaco
                final = fluxo.get_final_message()
                medido = True
                self._medir(final)
            finally:
                if not medido:
                    self._medir_interrompido(fluxo, recebeu)

    def _medir_interrompido(self, fluxo: Any, recebeu: bool) -> None:
        try:
            parcial = _uso(fluxo.current_message_snapshot.usage)
        except Exception:
            parcial = Uso(0, 0)
        if recebeu:
            parcial = Uso(
                parcial.entrada, MAX_TOKENS_GERACAO, parcial.cache_leitura, parcial.cache_escrita
            )
        if parcial != Uso(0, 0):
            self._medidor(self.modelo, parcial)

    def gerar_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        resposta = self.sdk.messages.create(
            model=self.modelo,
            max_tokens=MAX_TOKENS_JSON,
            system=sistema,
            messages=[{"role": "user", "content": texto}],
            output_config={
                "effort": self.esforco,
                "format": {"type": "json_schema", "schema": esquema},
            },
        )
        self._medir(resposta)
        bloco = next(b for b in resposta.content if b.type == "text")
        return json.loads(bloco.text)
