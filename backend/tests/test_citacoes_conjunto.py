"""Extração e normalização contra a base e o conjunto de teste (RN-202, RN-303, RN-804)."""

from datetime import date

import pytest

from avaliacao.gerador.__main__ import ARQ_CASOS
from avaliacao.gerador.escrita import Forma, escrever_citacao, escrever_t7
from avaliacao.modelo import Caso, Transformacao, ler_casos
from ipsis.base.apelidos import expressoes_do_diploma
from ipsis.base.arquivos import ler_diplomas, ler_dispositivos
from ipsis.citations.extracao import extrair_por_regra
from ipsis.citations.normalizacao import NormaEscrita, normalizar
from ipsis.domain import TipoDiploma

from .conftest import DIR_BASE

HOJE = date(2026, 12, 1)


@pytest.fixture(scope="module")
def casos() -> list[Caso]:
    return ler_casos(ARQ_CASOS)


def test_rn804_recall_da_extracao_no_conjunto_injetado(casos: list[Caso]) -> None:
    """Cada caso tem uma citação: a extração acha exatamente ela, com o texto citado do ouro,
    e a normalização chega ao dispositivo que a citação escrita aponta."""
    for caso in casos:
        (ouro,) = caso.citacoes
        (c,) = extrair_por_regra(caso.texto)
        assert (c.inicio, c.fim, c.trecho) == (ouro.inicio, ouro.fim, ouro.trecho), caso.id
        assert c.texto_citado == ouro.texto_citado, caso.id
        n = normalizar(c, hoje=HOJE)
        if caso.transformacao is Transformacao.T9:
            assert n.diploma_id is None and n.norma is None and not n.apelido_desconhecido
            assert n.caminho == (ouro.dispositivo_citado or "").split(":", 1)[1], caso.id
        elif caso.transformacao in (Transformacao.T1, Transformacao.FORA_DA_BASE):
            urn = (caso.evidencia or {})["urn"]
            ano, numero = urn.rsplit(":", 1)[1].split(";")
            assert n.norma == NormaEscrita(TipoDiploma.LEI, int(numero), int(ano)), caso.id
            assert n.diploma_id is None and n.caminho == "art1", caso.id
        else:
            assert n.dispositivo_id == ouro.dispositivo_citado, caso.id
            assert n.hierarquia_impossivel is (caso.transformacao is Transformacao.T7), caso.id
            if n.hierarquia_impossivel:
                assert n.leitura_alternativa_id == ouro.dispositivo_correto, caso.id


def test_rn303_ida_e_volta_de_todo_dispositivo_da_base() -> None:
    """Todo ID da base, escrito em cada forma da RN-202 com um apelido do diploma, volta ao ID."""
    for diploma in ler_diplomas(DIR_BASE):
        apelidos = expressoes_do_diploma(diploma.id)
        for i, d in enumerate(ler_dispositivos(DIR_BASE, diploma.id)):
            apelido = apelidos[i % len(apelidos)]
            for forma in Forma:
                cit, _ = escrever_citacao(d.id, apelido, forma, por_extenso=bool(i % 2))
                (c,) = extrair_por_regra(f"Veja {cit}.")
                assert c.trecho == cit, (d.id, forma)
                assert normalizar(c, hoje=HOJE).dispositivo_id == d.id, (d.id, cit)


def test_rn305_ida_e_volta_do_t7() -> None:
    for diploma in ler_diplomas(DIR_BASE):
        for d in ler_dispositivos(DIR_BASE, diploma.id):
            partes = d.id.split(":", 1)[1].split(".")
            if len(partes) != 2 or not (
                partes[1][:3] in ("inc", "par") and partes[1][3:].isdigit()
            ):
                continue
            # O ID dos diplomas da RN-102 (CC_1916) não é apelido: usa a primeira expressão.
            cit = escrever_t7(d.id, expressoes_do_diploma(diploma.id)[0])
            (c,) = extrair_por_regra(f"Veja o {cit}.")
            n = normalizar(c, hoje=HOJE)
            assert n.hierarquia_impossivel and n.leitura_alternativa_id == d.id, cit
