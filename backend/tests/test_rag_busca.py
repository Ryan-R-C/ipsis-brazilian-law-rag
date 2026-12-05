"""Busca do RAG (TEC-3: artigo inteiro) e busca de candidatos (RN-405).

Base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

from pathlib import Path

import numpy as np
import pytest

from ipsis.rag.search import HybridSearch, article_text
from ipsis.validator.indice import IndiceBase
from tests.test_validador import F_ART1, F_ART1_INC1, F_ART1_INC2, F_ART4, F_OUTRO, _repo


@pytest.fixture(scope="module")
def indice() -> IndiceBase:
    return IndiceBase(_repo())


class EmbedderFalso:
    """Vetores fixos: o texto com uma das `palavras` aponta para o eixo 1; o resto, para o 0."""

    name = "falso"

    def __init__(self, *palavras: str) -> None:
        self.palavras = palavras
        self.chamadas: list[int] = []

    def embed(self, textos: list[str]) -> np.ndarray:
        self.chamadas.append(len(textos))
        return np.array(
            [[0.0, 1.0] if any(p in t for p in self.palavras) else [1.0, 0.0] for t in textos]
        )


def test_rag_recupera_artigo_inteiro_com_descendentes(indice: IndiceBase) -> None:
    busca = HybridSearch(indice)
    assert busca.retrieve(F_ART1_INC1, 3)[0] == "CC:art1"
    texto = article_text(indice, "CC:art1")
    assert F_ART1 in texto and F_ART1_INC1 in texto and F_ART1_INC2 in texto


def test_rag_nao_recupera_artigo_revogado_nem_diploma_revogado(indice: IndiceBase) -> None:
    achados = HybridSearch(indice).retrieve(F_ART4, 10)
    assert "CC:art4" not in achados and "CC_1916:art9" not in achados


def test_rag_busca_e_deterministica(indice: IndiceBase) -> None:
    consulta = "o gato e a coruja"
    assert HybridSearch(indice).retrieve(consulta, 5) == HybridSearch(indice).retrieve(consulta, 5)


def test_rag_sem_palavra_em_comum_nao_recupera_nada_so_pelo_lexico(indice: IndiceBase) -> None:
    assert HybridSearch(indice).retrieve("xyzzy plugh", 5) == []


def test_rag_busca_semantica_entra_na_fusao(indice: IndiceBase) -> None:
    busca = HybridSearch(indice, EmbedderFalso("sintetico", "xyzzy"))
    # Sem palavra em comum com a base, só a busca semântica acha: os artigos com "sintetico".
    achados = busca.retrieve("xyzzy plugh", 2)
    assert achados == ["CC:art8", "CC:art9"]


def test_rn405_buscar_fica_no_diploma(indice: IndiceBase) -> None:
    busca = HybridSearch(indice)
    assert busca.buscar(F_OUTRO, "CPC")[0] == "CPC:art1"
    assert all(i.startswith("CC:") for i in busca.buscar(F_OUTRO, "CC"))


def test_rag_embeddings_guardados_em_cache(indice: IndiceBase, tmp_path: Path) -> None:
    e1 = EmbedderFalso("sintetico", "xyzzy")
    HybridSearch(indice, e1, cache_dir=tmp_path)
    e2 = EmbedderFalso("sintetico", "xyzzy")
    b2 = HybridSearch(indice, e2, cache_dir=tmp_path)
    assert e2.chamadas == []  # leu do cache
    b2.retrieve("sintetico", 1)
    assert e2.chamadas == [1]  # só a consulta
