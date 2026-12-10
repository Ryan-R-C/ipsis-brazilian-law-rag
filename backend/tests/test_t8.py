"""RN-408: juiz T8 experimental. O resultado vai só para `experimental_t8`; o estado não muda
e nada disso aparece na API (MVP).

Base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

from typing import Any

import pytest

from ipsis.api.esquemas import CitacaoSaida
from ipsis.config import Config
from ipsis.domain import CitationState
from ipsis.llm.judge import SCHEMA, LLMJudge
from ipsis.validator.index import BaseIndex
from ipsis.validator.t8 import apply_t8
from ipsis.validator.validation import Validator
from tests.conftest import ConsultaFalsa
from tests.test_validador import F_ART1, _repo

C = CitationState
CERTA = "O gato pula o muro, segundo o art. 1º do CC. Outra frase qualquer."
COM_ERRADA = "O gato pula o muro, segundo o art. 1º do CC. Já o art. 99 do CC diz outra coisa."


class JuizFalso:
    def __init__(self, veredito: str = "NAO_SUSTENTA", erro: Exception | None = None) -> None:
        self.veredito = veredito
        self.erro = erro
        self.chamadas: list[tuple[str, str, str]] = []

    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]:
        self.chamadas.append((claim, provision_id, official_text))
        if self.erro is not None:
            raise self.erro
        return {"veredito": self.veredito, "justificativa": "j"}


@pytest.fixture(scope="module")
def indice() -> BaseIndex:
    return BaseIndex(_repo())


def _verificar(indice: BaseIndex, texto: str, juiz: JuizFalso, *, ligado: bool = True) -> Any:
    config = Config(t8_experimental=ligado)
    v = Validator(indice, ConsultaFalsa(None), config).check_text(texto)
    return v, apply_t8(texto, v, indice, juiz, config)


def test_rn408_desligado_nao_chama_juiz(indice: BaseIndex) -> None:
    juiz = JuizFalso()
    antes, depois = _verificar(indice, CERTA, juiz, ligado=False)
    assert juiz.chamadas == []
    assert depois == antes
    assert all(r.experimental_t8 is None for r in depois.results)


def test_rn408_juiz_nao_muda_estado(indice: BaseIndex) -> None:
    antes, depois = _verificar(indice, CERTA, JuizFalso("NAO_SUSTENTA"))
    [a], [d] = antes.results, depois.results
    assert d.state is C.CONFERIDA
    assert d.experimental_t8 == {"veredito": "NAO_SUSTENTA", "justificativa": "j"}
    # Tudo o mais fica igual: estado, erros, explicação e texto corrigido.
    assert d.state == a.state and d.errors == a.errors and d.explanation == a.explanation
    assert depois.corrected_text == antes.corrected_text


def test_rn408_so_conferidas_vao_ao_juiz(indice: BaseIndex) -> None:
    juiz = JuizFalso()
    _, depois = _verificar(indice, COM_ERRADA, juiz)
    estados = [r.state for r in depois.results]
    assert C.CONFERIDA in estados and len(estados) == 2
    assert [d for _, d, _ in juiz.chamadas] == ["CC:art1"]
    for r in depois.results:
        assert (r.experimental_t8 is not None) == (r.state is C.CONFERIDA)


def test_rn408_juiz_recebe_frase_sem_citacao_e_texto_da_base(indice: BaseIndex) -> None:
    juiz = JuizFalso()
    _verificar(indice, CERTA, juiz)
    [(afirmacao, dispositivo, oficial)] = juiz.chamadas
    assert "art. 1º" not in afirmacao and "gato pula o muro" in afirmacao
    assert dispositivo == "CC:art1"
    assert oficial == indice.full_text("CC:art1")
    assert F_ART1 in oficial


def test_rn408_falha_do_juiz_nao_bloqueia(indice: BaseIndex) -> None:
    _, depois = _verificar(indice, CERTA, JuizFalso(erro=RuntimeError("x")))
    [d] = depois.results
    assert d.state is C.CONFERIDA
    assert d.experimental_t8 == {"veredito": None, "falha": "RuntimeError"}


def test_rn408_api_nao_expoe_experimental_t8() -> None:
    assert not any("t8" in nome for nome in CitacaoSaida.model_fields)


class _ModeloJson:
    def __init__(self, resposta: Any) -> None:
        self.resposta = resposta
        self.pedidos: list[tuple[str, str, dict[str, Any]]] = []

    def generate(self, *_: Any) -> Any:
        raise AssertionError("não usado")

    def generate_json(self, sistema: str, texto: str, esquema: dict[str, Any]) -> Any:
        self.pedidos.append((sistema, texto, esquema))
        return self.resposta


def test_rn408_juiz_por_llm_devolve_veredito() -> None:
    modelo = _ModeloJson({"veredito": "SUSTENTA", "justificativa": "ok"})
    saida = LLMJudge(modelo).judge("afirmação", "CC:art1", "texto oficial")
    assert saida == {"veredito": "SUSTENTA", "justificativa": "ok"}
    [(_, texto, esquema)] = modelo.pedidos
    assert "afirmação" in texto and "texto oficial" in texto and "art. 1º do CC" in texto
    assert esquema is SCHEMA


@pytest.mark.parametrize(
    "resposta",
    [{"veredito": "TALVEZ", "justificativa": "x"}, {"veredito": "SUSTENTA"}, "SUSTENTA"],
)
def test_rn408_juiz_por_llm_recusa_formato_invalido(resposta: Any) -> None:
    with pytest.raises(ValueError):
        LLMJudge(_ModeloJson(resposta)).judge("a", "CC:art1", "t")


def test_rn408_sem_afirmacao_nao_chama_juiz(indice: BaseIndex) -> None:
    juiz = JuizFalso()
    _, depois = _verificar(indice, "Art. 1º do CC.", juiz)
    assert juiz.chamadas == []
    assert all(r.experimental_t8 is None for r in depois.results)
