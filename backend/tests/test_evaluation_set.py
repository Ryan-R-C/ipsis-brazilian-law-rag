"""Conjunto de teste versionado (RN-801, RN-802, RN-806), conferido contra a base."""

import re
import unicodedata
from pathlib import Path

import pytest

from evaluation.composition import composition_problems, label_problems
from evaluation.generator.__main__ import CASES_FILE, generate
from evaluation.generator.passages import GeneratorIndex, strong_normalize
from evaluation.generator.transformations import MIN_GENERATED_QUOTE_WORDS, STATUTE_NUMBERS
from evaluation.model import NONEXISTENT, Case, Transformation, read_cases, serialize
from ipsis.base.files import read_amendment_blocks, read_statutes
from ipsis.config import load_config
from ipsis.domain import CitationState, ErrorType, ProvisionStatus

from .conftest import DIR_BASE

REPETIDOS = (Transformation.CORRECT_REPEATED_QUOTE, Transformation.TRAP_AMBIGUOUS)


@pytest.fixture(scope="module")
def casos() -> list[Case]:
    return read_cases(CASES_FILE)


@pytest.fixture(scope="module")
def indice() -> GeneratorIndex:
    return GeneratorIndex.load(DIR_BASE)


def test_rn801_todo_caso_tem_rotulo_ouro_completo(casos: list[Case]) -> None:
    assert [p for c in casos for p in label_problems(c)] == []
    assert len({c.id for c in casos}) == len(casos)


def test_rn802_composicao_minima_e_corretas_ao_menos_iguais(casos: list[Case]) -> None:
    assert composition_problems(casos, load_config().min_cases_per_type) == []


def test_rn801_dispositivo_correto_existe_na_base(
    casos: list[Case], indice: GeneratorIndex
) -> None:
    for caso in casos:
        (c,) = caso.citations
        if c.correct_provision not in (None, NONEXISTENT):
            assert c.correct_provision in indice.provisions, caso.id


def test_rn501_alvo_de_correcao_esta_vigente(casos: list[Case], indice: GeneratorIndex) -> None:
    for caso in casos:
        (c,) = caso.citations
        if c.state in (CitationState.CORRIGIDA, CitationState.CONFERIDA):
            assert indice.in_force_with_ancestors(c.correct_provision or ""), caso.id


def test_rn803_t6_cita_dispositivo_nao_vigente(casos: list[Case], indice: GeneratorIndex) -> None:
    for caso in casos:
        if caso.transformation is Transformation.T6:
            (c,) = caso.citations
            status = indice.provisions[c.correct_provision or ""].status
            assert status is not ProvisionStatus.IN_FORCE, caso.id


def test_rn806_trecho_dos_casos_vem_da_base(casos: list[Case], indice: GeneratorIndex) -> None:
    """Trecho citado sem alteração: aparece uma só vez na base, no texto do dispositivo de origem.
    Trecho alterado (T5): não aparece em lugar nenhum da base."""
    for caso in casos:
        (c,) = caso.citations
        if c.quoted_text is None:
            continue
        forte = strong_normalize(c.quoted_text)
        t = caso.transformation
        if t in (Transformation.T5_LIGHT, Transformation.T5_HEAVY):
            assert not indice.occurs(forte), caso.id
        elif t in REPETIDOS:
            assert indice.occurs(forte) and not indice.in_block_strong(forte), caso.id
        elif t is Transformation.TRAP_BLOCK:
            assert indice.unique_among_provisions(forte, caso.origin or ""), caso.id
            assert indice.in_block_strong(forte), caso.id
        else:
            assert indice.unique_in(forte, caso.origin or ""), caso.id


def test_rn803_t1_e_fora_da_base_tem_prova_do_lexml(casos: list[Case]) -> None:
    esperado = {Transformation.T1: False, Transformation.FORA_DA_BASE: True}
    for caso in casos:
        if caso.transformation in esperado:
            assert caso.evidence is not None, caso.id
            assert caso.evidence["existe"] is esperado[caso.transformation], caso.id
            assert caso.evidence["url"].startswith("https://www.lexml.gov.br/urn/"), caso.id


def test_rn806_conjunto_reproduzivel_a_partir_da_base(casos: list[Case]) -> None:
    """Regenerar sem rede, com as consultas guardadas ao LexML, dá o mesmo arquivo."""
    por_tipo = sum(1 for c in casos if c.transformation is Transformation.T2)
    regenerados, _, _ = generate(por_tipo, offline=True)
    assert serialize(regenerados) == Path(CASES_FILE).read_text(encoding="utf-8")


def test_rn404_trecho_gerado_respeita_minimo_de_palavras(casos: list[Case]) -> None:
    """Se MIN_PALAVRAS_TEXTO_CITADO subir acima do tamanho dos trechos, T3/T4 deixam de corrigir."""
    minimo = load_config().min_quoted_text_words
    assert minimo <= MIN_GENERATED_QUOTE_WORDS
    for caso in casos:
        if caso.transformation in (Transformation.T3, Transformation.T4, Transformation.CORRECT):
            (c,) = caso.citations
            if c.quoted_text is not None:
                assert len(c.quoted_text.split()) >= MIN_GENERATED_QUOTE_WORDS, caso.id
        if caso.transformation is Transformation.TRAP_SHORT:
            (c,) = caso.citations
            assert len((c.quoted_text or "").split()) < minimo, caso.id


def test_rn402_alvos_citados_coerentes_com_o_rotulo(
    casos: list[Case], indice: GeneratorIndex
) -> None:
    """T2: o citado não existe. T3/T4: o citado não existe (3b) ou está vigente na linha (5b).
    T7: a leitura errada não existe (3a)."""
    ultimo = {d: indice.last_article_number(d) for d in indice.statutes}
    for caso in casos:
        (c,) = caso.citations
        citado = c.cited_provision
        if caso.transformation in (Transformation.T2, Transformation.TRAP_SHORT):
            assert citado and citado not in indice.provisions, caso.id
            diploma, caminho = citado.split(":", 1)
            assert int(re.match(r"art(\d+)", caminho)[1]) > ultimo[diploma], caso.id  # type: ignore[index]
        elif caso.transformation is Transformation.TRAP_AMBIGUOUS:
            assert citado, caso.id
            if citado in indice.provisions:
                assert indice.in_force_with_ancestors(citado) and c.correct_provision == citado, (
                    caso.id
                )
                assert c.errors == (ErrorType.T5,), caso.id
            else:
                assert (c.correct_provision, c.errors) == (NONEXISTENT, (ErrorType.T2,)), caso.id
        elif caso.transformation in (
            Transformation.T3,
            Transformation.T4,
            Transformation.T7,
            Transformation.TRAP_BLOCK,
        ):
            assert citado and citado != c.correct_provision, caso.id
            if caso.transformation is Transformation.T7:
                assert citado not in indice.provisions, caso.id
            elif citado in indice.provisions:
                assert indice.in_force_with_ancestors(citado), caso.id


def test_rn103_numeros_excluidos_incluem_os_da_base() -> None:
    numeros = {d.number for d in read_statutes(DIR_BASE) if d.number is not None}
    assert numeros <= STATUTE_NUMBERS


def _rn404(texto: str) -> str:
    """Normalização da RN-404, independente do gerador (sem retirar a pontuação interna)."""
    t = unicodedata.normalize("NFC", texto).lower()
    t = re.sub(r"[“”«»\"]", '"', t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[–—]", "-", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(".,;:!?").strip()


def test_rn404_trecho_unico_pela_normalizacao_da_rn(
    casos: list[Case], indice: GeneratorIndex
) -> None:
    """Conferência independente: pelo texto integral (RN-404), o dispositivo mais profundo que
    contém o trecho é só a origem, e nenhum bloco de alteração o contém (RN-402 v1.4)."""
    bruto: dict[str, str] = {}

    def montar(id_: str) -> str:
        if id_ not in bruto:
            partes = [indice.provisions[id_].text]
            partes += [montar(f) for f in indice.children.get(id_, [])]
            bruto[id_] = " ".join(partes)
        return bruto[id_]

    integral = {id_: _rn404(montar(id_)) for id_ in indice.provisions}
    blocos = [
        _rn404(b.text)
        for d in read_statutes(DIR_BASE)
        for b in read_amendment_blocks(DIR_BASE, d.id)
    ]
    for caso in casos:
        (c,) = caso.citations
        if c.quoted_text is None:
            continue
        q = _rn404(c.quoted_text)
        contem = {i for i, t in integral.items() if q in t}
        t = caso.transformation
        if t in (Transformation.T5_LIGHT, Transformation.T5_HEAVY):
            assert not contem, caso.id
            continue
        profundos = {i for i in contem if not any(f in contem for f in indice.children.get(i, []))}
        em_bloco = any(q in b for b in blocos)
        if t in REPETIDOS:
            vigentes = {i for i in profundos if indice.in_force_with_ancestors(i)}
            assert len(vigentes) >= 2 and not em_bloco, caso.id  # RN-406
            # 5a: o trecho está no citado (correta) ou não está (armadilha).
            dentro = c.cited_provision in contem
            assert dentro is (t is Transformation.CORRECT_REPEATED_QUOTE), caso.id
        else:
            assert profundos == {caso.origin}, caso.id
            assert em_bloco is (t is Transformation.TRAP_BLOCK), caso.id
