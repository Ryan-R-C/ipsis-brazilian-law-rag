"""RN-405 (busca da frase da afirmação nos candidatos) e RN-201 no `validar_texto`.

Base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

import logging
from collections.abc import Sequence

import pytest

from ipsis.citations.extraction import LLMCitation
from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import CitationState, ErrorType, ExtractionMethod
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import ConsultaFalsa
from tests.test_validador import F_REPETIDA, _repo

C = CitationState


class BuscaFalsa:
    def __init__(self, resposta: list[str], erro: bool = False) -> None:
        self.resposta = resposta
        self.erro = erro
        self.pedidos: list[tuple[str, str]] = []

    def search(self, sentence: str, statute_id: str) -> list[str]:
        self.pedidos.append((sentence, statute_id))
        if self.erro:
            raise RuntimeError("busca indisponível")
        return self.resposta


class ExtratorFalso:
    def __init__(self, resposta: list[LLMCitation]) -> None:
        self.resposta = resposta
        self.trechos: list[str] = []

    def extract(self, trecho: str) -> Sequence[LLMCitation]:
        self.trechos.append(trecho)
        return self.resposta


@pytest.fixture(scope="module")
def indice() -> BaseIndex:
    return BaseIndex(_repo())


def _validador(indice: BaseIndex, busca: BuscaFalsa | None) -> Validator:
    return Validator(indice, ConsultaFalsa(None), Config(), search=busca)


def test_rn405_busca_recebe_a_frase_sem_a_citacao_e_o_diploma(indice: BaseIndex) -> None:
    busca = BuscaFalsa(["CC:art6"])
    texto = "Antes. Segundo o art. 99 do CC, a coruja voa de noite. Depois."
    (r,) = _validador(indice, busca).validate_text(texto)
    assert (r.state, r.errors) == (C.DIVERGENTE, (ErrorType.T2,))
    assert busca.pedidos == [("Segundo o , a coruja voa de noite.", "CC")]


def test_rn405_busca_da_afirmacao_vem_antes_dos_vizinhos(indice: BaseIndex) -> None:
    sem = _validador(indice, None).validate_text("O art. 99 do CC diz algo.")[0]
    assert sem.candidates == ("CC:art9", "CC:art8")
    com = _validador(indice, BuscaFalsa(["CC:art6"])).validate_text("O art. 99 do CC diz algo.")
    assert com[0].candidates == ("CC:art6", "CC:art9", "CC:art8")


def test_rn405_similaridade_com_o_texto_citado_vem_antes_da_busca(indice: BaseIndex) -> None:
    texto = f"O art. 99 do CC diz “{F_REPETIDA}”."
    (r,) = _validador(indice, BuscaFalsa(["CC:art6"])).validate_text(texto)
    assert r.state is C.DIVERGENTE
    assert r.candidates == ("CC:art3", "CC:art5", "CC:art6")


def test_rn405_busca_fica_no_mesmo_diploma(indice: BaseIndex) -> None:
    (r,) = _validador(indice, BuscaFalsa(["CPC:art1", "CC:art6"])).validate_text(
        "O art. 99 do CC diz algo."
    )
    assert r.candidates == ("CC:art6", "CC:art9", "CC:art8")


def test_rn405_candidato_da_busca_nunca_vira_correcao(indice: BaseIndex) -> None:
    (r,) = _validador(indice, BuscaFalsa(["CC:art1"])).validate_text("O art. 99 do CC diz algo.")
    assert (r.state, r.correction) == (C.DIVERGENTE, None)
    assert r.candidates[0] == "CC:art1"


def test_rn405_busca_que_falha_so_tira_os_candidatos_dela(
    indice: BaseIndex, caplog: pytest.LogCaptureFixture
) -> None:
    texto = "O art. 99 do CC diz algo sigiloso."
    with caplog.at_level(logging.WARNING):
        (r,) = _validador(indice, BuscaFalsa([], erro=True)).validate_text(texto)
    assert (r.state, r.candidates) == (C.DIVERGENTE, ("CC:art9", "CC:art8"))
    assert "sigiloso" not in caplog.text  # RN-701


def test_rn405_busca_nao_roda_fora_de_divergente(indice: BaseIndex) -> None:
    busca = BuscaFalsa(["CC:art6"])
    (r,) = _validador(indice, busca).validate_text("O art. 1º do CC diz algo.")
    assert r.state is C.CONFERIDA and busca.pedidos == []


def test_rn201_validar_texto_usa_o_extrator_llm(indice: BaseIndex) -> None:
    texto = "Conforme o primeiro artigo do CC, vale a regra."
    trecho = "primeiro artigo do CC"
    llm = ExtratorFalso([LLMCitation(trecho, "CC", "art. 1", None)])
    v = _validador(indice, None)
    assert [r.state for r in v.validate_text(texto)] == [C.REFERENCIA_GENERICA]
    (r,) = v.validate_text(texto, llm_extractor=llm)
    assert llm.trechos == [texto]
    assert r.citation.extraction_method is ExtractionMethod.LLM
    assert (r.state, r.provision_id) == (C.CONFERIDA, "CC:art1")
    assert v.check_text(texto, llm_extractor=llm).results[0].state is C.CONFERIDA


# --- Citação extraída por LLM nunca vira CORRIGIDA (decisão do usuário, etapa 7; RN-503) ------


def test_rn503_citacao_do_llm_que_seria_corrigida_vira_divergente(indice: BaseIndex) -> None:
    from tests.test_validador import F_ART2

    texto = f"Conforme o primeiro artigo do CC, “{F_ART2}”."
    llm = ExtratorFalso([LLMCitation("primeiro artigo do CC", "CC", "art. 1", F_ART2)])
    v = _validador(indice, None).check_text(texto, llm_extractor=llm)
    (r,) = v.results
    assert (r.state, r.correction, r.provision_id) == (C.DIVERGENTE, None, None)
    assert r.errors == (ErrorType.T3,) and r.candidates == ("CC:art2",)
    assert "LLM" in r.explanation and len(r.explanation) <= 200
    assert r.explanation == explain(Reason.LLM_CORRECTION, new=write_id("CC:art2"))
    assert v.corrected_text == texto


def test_rn503_t5_do_llm_tambem_nao_corrige(indice: BaseIndex) -> None:
    from tests.test_validador import F_ART1

    palavras = F_ART1.split()
    alterado = " ".join(palavras[:5] + palavras[6:])
    texto = f"Conforme o primeiro artigo do CC, “{alterado}”."
    llm = ExtratorFalso([LLMCitation("primeiro artigo do CC", "CC", "art. 1", alterado)])
    (r,) = _validador(indice, None).validate_text(texto, llm_extractor=llm)
    assert (r.state, r.correction) == (C.DIVERGENTE, None)
    assert ErrorType.T5 in r.errors and r.candidates == ("CC:art1",)


def test_rn503_a_mesma_citacao_por_regra_continua_corrigida(indice: BaseIndex) -> None:
    from tests.test_validador import F_ART2

    (r,) = _validador(indice, None).validate_text(f"Conforme o art. 1º do CC, “{F_ART2}”.")
    assert r.state is C.CORRIGIDA
