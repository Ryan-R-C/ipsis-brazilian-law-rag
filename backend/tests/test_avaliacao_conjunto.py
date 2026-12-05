"""Conjunto de teste versionado (RN-801, RN-802, RN-806), conferido contra a base."""

import re
import unicodedata
from pathlib import Path

import pytest

from avaliacao.composicao import problemas_de_composicao, problemas_de_rotulo
from avaliacao.gerador.__main__ import ARQ_CASOS, gerar
from avaliacao.gerador.transformacoes import MIN_PALAVRAS_TRECHO_GERADO, NUMEROS_DOS_DIPLOMAS
from avaliacao.gerador.trechos import IndiceBase, normalizar_forte
from avaliacao.modelo import INEXISTENTE, Caso, Transformacao, ler_casos, serializar
from ipsis.base.files import read_amendment_blocks, read_statutes
from ipsis.config import carregar_config
from ipsis.domain import CitationState, ErrorType, ProvisionStatus

from .conftest import DIR_BASE

REPETIDOS = (Transformacao.CORRETA_TRECHO_REPETIDO, Transformacao.ARMADILHA_AMBIGUO)


@pytest.fixture(scope="module")
def casos() -> list[Caso]:
    return ler_casos(ARQ_CASOS)


@pytest.fixture(scope="module")
def indice() -> IndiceBase:
    return IndiceBase.carregar(DIR_BASE)


def test_rn801_todo_caso_tem_rotulo_ouro_completo(casos: list[Caso]) -> None:
    assert [p for c in casos for p in problemas_de_rotulo(c)] == []
    assert len({c.id for c in casos}) == len(casos)


def test_rn802_composicao_minima_e_corretas_ao_menos_iguais(casos: list[Caso]) -> None:
    assert problemas_de_composicao(casos, carregar_config().min_casos_por_tipo) == []


def test_rn801_dispositivo_correto_existe_na_base(casos: list[Caso], indice: IndiceBase) -> None:
    for caso in casos:
        (c,) = caso.citacoes
        if c.dispositivo_correto not in (None, INEXISTENTE):
            assert c.dispositivo_correto in indice.dispositivos, caso.id


def test_rn501_alvo_de_correcao_esta_vigente(casos: list[Caso], indice: IndiceBase) -> None:
    for caso in casos:
        (c,) = caso.citacoes
        if c.estado in (CitationState.CORRIGIDA, CitationState.CONFERIDA):
            assert indice.vigente_na_linha(c.dispositivo_correto or ""), caso.id


def test_rn803_t6_cita_dispositivo_nao_vigente(casos: list[Caso], indice: IndiceBase) -> None:
    for caso in casos:
        if caso.transformacao is Transformacao.T6:
            (c,) = caso.citacoes
            status = indice.dispositivos[c.dispositivo_correto or ""].status
            assert status is not ProvisionStatus.IN_FORCE, caso.id


def test_rn806_trecho_dos_casos_vem_da_base(casos: list[Caso], indice: IndiceBase) -> None:
    """Trecho citado sem alteração: aparece uma só vez na base, no texto do dispositivo de origem.
    Trecho alterado (T5): não aparece em lugar nenhum da base."""
    for caso in casos:
        (c,) = caso.citacoes
        if c.texto_citado is None:
            continue
        forte = normalizar_forte(c.texto_citado)
        t = caso.transformacao
        if t in (Transformacao.T5_LEVE, Transformacao.T5_PESADA):
            assert not indice.ocorre(forte), caso.id
        elif t in REPETIDOS:
            assert indice.ocorre(forte) and not indice.em_bloco_forte(forte), caso.id
        elif t is Transformacao.ARMADILHA_BLOCO:
            assert indice.unico_entre_dispositivos(forte, caso.origem or ""), caso.id
            assert indice.em_bloco_forte(forte), caso.id
        else:
            assert indice.unico_em(forte, caso.origem or ""), caso.id


def test_rn803_t1_e_fora_da_base_tem_prova_do_lexml(casos: list[Caso]) -> None:
    esperado = {Transformacao.T1: False, Transformacao.FORA_DA_BASE: True}
    for caso in casos:
        if caso.transformacao in esperado:
            assert caso.evidencia is not None, caso.id
            assert caso.evidencia["existe"] is esperado[caso.transformacao], caso.id
            assert caso.evidencia["url"].startswith("https://www.lexml.gov.br/urn/"), caso.id


def test_rn806_conjunto_reproduzivel_a_partir_da_base(casos: list[Caso]) -> None:
    """Regenerar sem rede, com as consultas guardadas ao LexML, dá o mesmo arquivo."""
    por_tipo = sum(1 for c in casos if c.transformacao is Transformacao.T2)
    regenerados, _, _ = gerar(por_tipo, sem_rede=True)
    assert serializar(regenerados) == Path(ARQ_CASOS).read_text(encoding="utf-8")


def test_rn404_trecho_gerado_respeita_minimo_de_palavras(casos: list[Caso]) -> None:
    """Se MIN_PALAVRAS_TEXTO_CITADO subir acima do tamanho dos trechos, T3/T4 deixam de corrigir."""
    minimo = carregar_config().min_palavras_texto_citado
    assert minimo <= MIN_PALAVRAS_TRECHO_GERADO
    for caso in casos:
        if caso.transformacao in (Transformacao.T3, Transformacao.T4, Transformacao.CORRETA):
            (c,) = caso.citacoes
            if c.texto_citado is not None:
                assert len(c.texto_citado.split()) >= MIN_PALAVRAS_TRECHO_GERADO, caso.id
        if caso.transformacao is Transformacao.ARMADILHA_CURTO:
            (c,) = caso.citacoes
            assert len((c.texto_citado or "").split()) < minimo, caso.id


def test_rn402_alvos_citados_coerentes_com_o_rotulo(casos: list[Caso], indice: IndiceBase) -> None:
    """T2: o citado não existe. T3/T4: o citado não existe (3b) ou está vigente na linha (5b).
    T7: a leitura errada não existe (3a)."""
    ultimo = {d: indice.ultimo_numero_de_artigo(d) for d in indice.diplomas}
    for caso in casos:
        (c,) = caso.citacoes
        citado = c.dispositivo_citado
        if caso.transformacao in (Transformacao.T2, Transformacao.ARMADILHA_CURTO):
            assert citado and citado not in indice.dispositivos, caso.id
            diploma, caminho = citado.split(":", 1)
            assert int(re.match(r"art(\d+)", caminho)[1]) > ultimo[diploma], caso.id  # type: ignore[index]
        elif caso.transformacao is Transformacao.ARMADILHA_AMBIGUO:
            assert citado, caso.id
            if citado in indice.dispositivos:
                assert indice.vigente_na_linha(citado) and c.dispositivo_correto == citado, caso.id
                assert c.erros == (ErrorType.T5,), caso.id
            else:
                assert (c.dispositivo_correto, c.erros) == (INEXISTENTE, (ErrorType.T2,)), caso.id
        elif caso.transformacao in (
            Transformacao.T3,
            Transformacao.T4,
            Transformacao.T7,
            Transformacao.ARMADILHA_BLOCO,
        ):
            assert citado and citado != c.dispositivo_correto, caso.id
            if caso.transformacao is Transformacao.T7:
                assert citado not in indice.dispositivos, caso.id
            elif citado in indice.dispositivos:
                assert indice.vigente_na_linha(citado), caso.id


def test_rn103_numeros_excluidos_incluem_os_da_base() -> None:
    numeros = {d.numero for d in read_statutes(DIR_BASE) if d.numero is not None}
    assert numeros <= NUMEROS_DOS_DIPLOMAS


def _rn404(texto: str) -> str:
    """Normalização da RN-404, independente do gerador (sem retirar a pontuação interna)."""
    t = unicodedata.normalize("NFC", texto).lower()
    t = re.sub(r"[“”«»\"]", '"', t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[–—]", "-", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(".,;:!?").strip()


def test_rn404_trecho_unico_pela_normalizacao_da_rn(casos: list[Caso], indice: IndiceBase) -> None:
    """Conferência independente: pelo texto integral (RN-404), o dispositivo mais profundo que
    contém o trecho é só a origem, e nenhum bloco de alteração o contém (RN-402 v1.4)."""
    bruto: dict[str, str] = {}

    def montar(id_: str) -> str:
        if id_ not in bruto:
            partes = [indice.dispositivos[id_].texto]
            partes += [montar(f) for f in indice.filhos.get(id_, [])]
            bruto[id_] = " ".join(partes)
        return bruto[id_]

    integral = {id_: _rn404(montar(id_)) for id_ in indice.dispositivos}
    blocos = [
        _rn404(b.texto)
        for d in read_statutes(DIR_BASE)
        for b in read_amendment_blocks(DIR_BASE, d.id)
    ]
    for caso in casos:
        (c,) = caso.citacoes
        if c.texto_citado is None:
            continue
        q = _rn404(c.texto_citado)
        contem = {i for i, t in integral.items() if q in t}
        t = caso.transformacao
        if t in (Transformacao.T5_LEVE, Transformacao.T5_PESADA):
            assert not contem, caso.id
            continue
        profundos = {i for i in contem if not any(f in contem for f in indice.filhos.get(i, []))}
        em_bloco = any(q in b for b in blocos)
        if t in REPETIDOS:
            vigentes = {i for i in profundos if indice.vigente_na_linha(i)}
            assert len(vigentes) >= 2 and not em_bloco, caso.id  # RN-406
            # 5a: o trecho está no citado (correta) ou não está (armadilha).
            dentro = c.dispositivo_citado in contem
            assert dentro is (t is Transformacao.CORRETA_TRECHO_REPETIDO), caso.id
        else:
            assert profundos == {caso.origem}, caso.id
            assert em_bloco is (t is Transformacao.ARMADILHA_BLOCO), caso.id
