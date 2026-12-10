"""`ipsis.llm`: cliente do provedor, extrator por LLM (RN-201, RN-208) e uso (RN-706).

O SDK do provedor é trocado por um cliente falso; nenhum teste chama a rede.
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


def _uso(entrada: int = 100, saida: int = 50) -> SimpleNamespace:
    return SimpleNamespace(
        input_tokens=entrada,
        output_tokens=saida,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
    )


@dataclass
class _Fluxo:
    partes: list[str]
    parada: str = "end_turn"
    pedidos: list[dict[str, Any]] = field(default_factory=list)
    erro: Exception | None = None

    def __enter__(self) -> "_Fluxo":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    @property
    def text_stream(self) -> Iterator[str]:
        if self.erro is not None:
            raise self.erro
        yield from self.partes

    @property
    def current_message_snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(usage=_uso(100, 1))

    def get_final_message(self) -> SimpleNamespace:
        return SimpleNamespace(stop_reason=self.parada, usage=_uso(), model="m")


class _SdkFalso:
    def __init__(
        self, partes: list[str] | None = None, parada: str = "end_turn", json_: str = ""
    ) -> None:
        self.pedidos: list[dict[str, Any]] = []
        fluxo = _Fluxo(partes or [], parada)
        self.fluxo = fluxo

        def stream(**kw: Any) -> _Fluxo:
            self.pedidos.append(kw)
            return fluxo

        def create(**kw: Any) -> SimpleNamespace:
            self.pedidos.append(kw)
            bloco = SimpleNamespace(type="text", text=json_)
            return SimpleNamespace(content=[bloco], stop_reason=parada, usage=_uso(), model="m")

        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))
        self.messages = SimpleNamespace(create=create)


def _cliente(sdk: _SdkFalso, usos: list[tuple[str, Usage]]) -> AnthropicClient:
    return AnthropicClient(
        model="modelo-x", effort="medium", meter=lambda m, u: usos.append((m, u)), sdk=sdk
    )


def test_gerar_devolve_os_pedacos_e_registra_o_uso() -> None:
    usos: list[tuple[str, Usage]] = []
    sdk = _SdkFalso(["Olá, ", "mundo."])
    partes = list(_cliente(sdk, usos).generate("sistema", [("user", "pergunta")]))
    assert partes == ["Olá, ", "mundo."]
    assert usos == [("modelo-x", Usage(100, 50))]
    (pedido,) = sdk.pedidos
    assert pedido["model"] == "modelo-x" and pedido["system"] == "sistema"
    assert pedido["messages"] == [{"role": "user", "content": "pergunta"}]
    assert pedido["output_config"] == {"effort": "medium"}


def test_gerar_recusa_do_modelo_vira_erro_e_registra_o_uso() -> None:
    usos: list[tuple[str, Usage]] = []
    with pytest.raises(ModelRefusal):
        list(_cliente(_SdkFalso(["x"], parada="refusal"), usos).generate("s", [("user", "p")]))
    assert len(usos) == 1


def test_rn706_resposta_interrompida_registra_estimativa_conservadora() -> None:
    """O usuário fechou a aba no meio do streaming: o uso real não chega, então conta o pior
    caso de saída (o limite de tokens), que é o lado seguro do teto."""
    usos: list[tuple[str, Usage]] = []
    g = _cliente(_SdkFalso(["a", "b", "c"]), usos).generate("s", [("user", "p")])
    assert next(g) == "a"
    g.close()
    assert usos == [("modelo-x", Usage(100, MAX_GENERATION_TOKENS))]


def test_rn706_erro_antes_do_primeiro_pedaco_registra_o_uso_parcial() -> None:
    usos: list[tuple[str, Usage]] = []
    sdk = _SdkFalso(["a"])
    sdk.fluxo.erro = RuntimeError("conexão caiu")
    with pytest.raises(RuntimeError):
        list(_cliente(sdk, usos).generate("s", [("user", "p")]))
    assert usos == [("modelo-x", Usage(100, 1))]


def test_gerar_resposta_cortada_vira_erro() -> None:
    with pytest.raises(IncompleteResponse):
        list(_cliente(_SdkFalso(["x"], parada="max_tokens"), []).generate("s", [("user", "p")]))


def test_precos_por_milhao_de_tokens() -> None:
    p = Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)
    assert p.cost(Usage(1_000_000, 0)) == pytest.approx(4.0)
    assert p.cost(Usage(0, 500_000)) == pytest.approx(10.0)
    # Sem preço próprio para o cache: a leitura conta como entrada (o preço real é menor) e a
    # escrita a 125% da entrada (estimativa conservadora para o teto, RN-706).
    assert p.cost(Usage(0, 0, cache_read=1_000_000, cache_write=1_000_000)) == pytest.approx(
        4.0 + 5.0
    )


def _json(citacoes: list[dict[str, object]]) -> str:
    return json.dumps({"citacoes": citacoes})


def test_rn201_extrator_llm_resposta_valida_vira_citacao() -> None:
    frase = "Conforme o primeiro artigo do CC, vale a regra."
    item = {
        "trecho": "primeiro artigo do CC",
        "diploma_escrito": "CC",
        "dispositivo_escrito": "art. 1",
        "texto_citado": None,
    }
    sdk = _SdkFalso(json_=_json([item]))
    extrator = LLMExtractor(_cliente(sdk, []))
    assert extrator.extract(frase) == [LLMCitation("primeiro artigo do CC", "CC", "art. 1", None)]
    (pedido,) = sdk.pedidos
    assert pedido["output_config"]["format"]["type"] == "json_schema"
    assert pedido["messages"] == [{"role": "user", "content": frase}]


@pytest.mark.parametrize(
    "resposta",
    [
        "não é json",
        json.dumps({"outra": []}),
        _json([{"trecho": "x"}]),  # campos faltando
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
def test_rn208_resposta_fora_do_formato_ignora_o_trecho(
    resposta: str, caplog: pytest.LogCaptureFixture
) -> None:
    extrator = LLMExtractor(_cliente(_SdkFalso(json_=resposta), []))
    texto = "Regra antes. Conforme o primeiro artigo do CC, vale a regra sigilosa. Fim."
    with caplog.at_level(logging.WARNING):
        r = extract_citations(texto, llm_extractor=extrator)
    assert r.llm_failures == 1
    assert [c.trecho for c in r.citations] == ["CC"]  # a genérica por regra continua
    assert "sigilosa" not in caplog.text  # RN-701


def test_rn208_recusa_do_modelo_na_extracao_ignora_o_trecho() -> None:
    sdk = _SdkFalso(json_=_json([]), parada="refusal")
    r = extract_citations(
        "Conforme o primeiro artigo do CC, vale.", llm_extractor=LLMExtractor(_cliente(sdk, []))
    )
    assert r.llm_failures == 1
