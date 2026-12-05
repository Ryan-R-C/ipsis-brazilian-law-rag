"""Cliente para provedores com API compatível com a da OpenAI (Chat Completions): OpenAI e Kimi.

O modelo e o esforço vêm do ambiente. Cada chamada informa o uso de tokens ao `medidor`, que
alimenta o teto de custo (RN-706). Nenhum texto vai para log (RN-701).
"""

import json
from collections.abc import Iterator, Sequence
from typing import Any

from ipsis.llm.cliente import (
    MAX_TOKENS_GERACAO,
    MAX_TOKENS_JSON,
    TIMEOUT_S,
    Medidor,
    Mensagem,
    RecusaDoModelo,
    RespostaIncompleta,
    Uso,
)
from ipsis.llm.provedores import Provedor

_RECUSA = {"content_filter"}
_CORTE = {"length"}


def _uso(u: Any) -> Uso:
    return Uso(
        int(getattr(u, "prompt_tokens", 0) or 0), int(getattr(u, "completion_tokens", 0) or 0)
    )


class ClienteCompativelOpenAI:
    """`ModeloDeTexto` sobre o SDK da OpenAI. `sdk` só é passado nos testes."""

    def __init__(
        self,
        provedor: Provedor,
        *,
        modelo: str,
        esforco: str,
        medidor: Medidor,
        base_url: str | None = None,
        sdk: Any = None,
        max_tokens_geracao: int = MAX_TOKENS_GERACAO,
    ) -> None:
        self.provedor = provedor
        self.modelo = modelo
        self.esforco = esforco
        self.max_tokens_geracao = max_tokens_geracao
        self._medidor = medidor
        self._base_url = base_url or provedor.base_url
        self._sdk = sdk

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            import os

            import openai  # só aqui: `llm/` é o único ponto de acesso ao provedor

            self._sdk = openai.OpenAI(
                api_key=os.environ.get(self.provedor.chave_env),
                base_url=self._base_url,
                timeout=TIMEOUT_S,
                max_retries=2,
            )
        return self._sdk

    def _parametros(self, max_tokens: int) -> dict[str, Any]:
        p: dict[str, Any] = {"model": self.modelo, self.provedor.param_max_tokens: max_tokens}
        if self.esforco and self.provedor.aceita_esforco:
            p["reasoning_effort"] = self.esforco
        return p

    @staticmethod
    def _conferir_fim(fim: str | None, recusa: str | None) -> None:
        if recusa or fim in _RECUSA:
            raise RecusaDoModelo
        if fim in _CORTE:
            raise RespostaIncompleta

    def gerar(self, sistema: str, mensagens: Sequence[Mensagem]) -> Iterator[str]:
        """Streaming. RN-706: o uso só chega no último pedaço do fluxo. Se a resposta for
        interrompida antes dele (o usuário fechou a página, a conexão caiu), conta o pior caso:
        a entrada a um token por caractere e, se algo já chegou, a saída máxima."""
        msgs = [{"role": "system", "content": sistema}] + [
            {"role": p, "content": t} for p, t in mensagens
        ]
        fluxo = self.sdk.chat.completions.create(
            messages=msgs,
            stream=True,
            stream_options={"include_usage": True},
            **self._parametros(self.max_tokens_geracao),
        )
        recebeu = False
        uso: Uso | None = None
        fim: str | None = None
        recusa: str | None = None
        try:
            for pedaco in fluxo:
                if getattr(pedaco, "usage", None) is not None:
                    uso = _uso(pedaco.usage)
                for escolha in pedaco.choices or ():
                    delta = escolha.delta
                    if getattr(delta, "refusal", None):
                        recusa = delta.refusal
                    if getattr(delta, "content", None):
                        recebeu = True
                        yield delta.content
                    if escolha.finish_reason:
                        fim = escolha.finish_reason
        finally:
            if uso is None:
                entrada = sum(len(m["content"]) for m in msgs)
                self._medidor(self.modelo, Uso(entrada, self.max_tokens_geracao if recebeu else 0))
            else:
                self._medidor(self.modelo, uso)
        self._conferir_fim(fim, recusa)

    def gerar_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        if self.provedor.esquema_estrito:
            formato: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {"name": "resposta", "schema": esquema, "strict": True},
            }
        else:
            # Modo objeto: o esquema vai no sistema, e quem chama valida a resposta.
            formato = {"type": "json_object"}
            sistema = (
                f"{sistema}\n\nResponda só com um objeto JSON que siga este esquema:\n"
                f"{json.dumps(esquema, ensure_ascii=False)}"
            )
        resposta = self.sdk.chat.completions.create(
            messages=[{"role": "system", "content": sistema}, {"role": "user", "content": texto}],
            response_format=formato,
            **self._parametros(MAX_TOKENS_JSON),
        )
        self._medidor(self.modelo, _uso(resposta.usage))
        escolha = resposta.choices[0]
        self._conferir_fim(escolha.finish_reason, getattr(escolha.message, "refusal", None))
        return json.loads(escolha.message.content or "")
