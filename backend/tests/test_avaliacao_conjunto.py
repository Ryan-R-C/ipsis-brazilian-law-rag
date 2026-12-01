"""Conjunto de teste versionado (RN-801, RN-802, RN-806), conferido contra a base."""

from pathlib import Path

import pytest

from avaliacao.composicao import problemas_de_composicao, problemas_de_rotulo
from avaliacao.gerador.__main__ import ARQ_CASOS, gerar
from avaliacao.gerador.trechos import IndiceBase, normalizar_forte
from avaliacao.modelo import INEXISTENTE, Caso, Transformacao, ler_casos, serializar
from ipsis.config import carregar_config
from ipsis.dominio import EstadoCitacao, StatusDispositivo

from .conftest import DIR_BASE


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
        if c.estado in (EstadoCitacao.CORRIGIDA, EstadoCitacao.CONFERIDA):
            assert indice.vigente_na_linha(c.dispositivo_correto or ""), caso.id


def test_rn803_t6_cita_dispositivo_nao_vigente(casos: list[Caso], indice: IndiceBase) -> None:
    for caso in casos:
        if caso.transformacao is Transformacao.T6:
            (c,) = caso.citacoes
            status = indice.dispositivos[c.dispositivo_correto or ""].status
            assert status is not StatusDispositivo.VIGENTE, caso.id


def test_rn806_trecho_dos_casos_vem_da_base(casos: list[Caso], indice: IndiceBase) -> None:
    """Trecho citado sem alteração: aparece uma só vez na base, no texto do dispositivo de origem.
    Trecho alterado (T5): não aparece em lugar nenhum da base."""
    for caso in casos:
        (c,) = caso.citacoes
        if c.texto_citado is None:
            continue
        forte = normalizar_forte(c.texto_citado)
        if caso.transformacao in (Transformacao.T5_LEVE, Transformacao.T5_PESADA):
            assert not indice.ocorre(forte), caso.id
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
