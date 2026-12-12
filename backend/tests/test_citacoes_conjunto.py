"""Extração e normalização contra a base e o conjunto de teste (RN-202, RN-303, RN-804)."""

from datetime import date

import pytest

from evaluation.generator.__main__ import CASES_FILE
from evaluation.generator.writing import Form, write_citation, write_t7
from evaluation.model import Case, Transformation, read_cases
from ipsis.base.aliases import statute_expressions
from ipsis.base.files import read_provisions, read_statutes
from ipsis.citations.extraction import extract_by_rule
from ipsis.citations.normalization import WrittenNorm, normalize_citation
from ipsis.domain import StatuteType

from .conftest import DIR_BASE

HOJE = date(2026, 12, 1)


@pytest.fixture(scope="module")
def casos() -> list[Case]:
    return read_cases(CASES_FILE)


def test_rn804_recall_da_extracao_no_conjunto_injetado(casos: list[Case]) -> None:
    """Cada caso tem uma citação: a extração acha exatamente ela, com o texto citado do ouro,
    e a normalização chega ao dispositivo que a citação escrita aponta."""
    for caso in casos:
        (ouro,) = caso.citations
        (c,) = extract_by_rule(caso.text)
        assert (c.start, c.end, c.span) == (ouro.start, ouro.end, ouro.span), caso.id
        assert c.quoted_text == ouro.quoted_text, caso.id
        n = normalize_citation(c, today=HOJE)
        if caso.transformation is Transformation.T9:
            assert n.statute_id is None and n.norm is None and not n.unknown_alias
            assert n.path == (ouro.cited_provision or "").split(":", 1)[1], caso.id
        elif caso.transformation in (Transformation.T1, Transformation.FORA_DA_BASE):
            urn = (caso.evidence or {})["urn"]
            ano, numero = urn.rsplit(":", 1)[1].split(";")
            assert n.norm == WrittenNorm(StatuteType.LAW, int(numero), int(ano)), caso.id
            assert n.statute_id is None and n.path == "art1", caso.id
        else:
            assert n.provision_id == ouro.cited_provision, caso.id
            assert n.impossible_hierarchy is (caso.transformation is Transformation.T7), caso.id
            if n.impossible_hierarchy:
                assert n.alternative_reading_id == ouro.correct_provision, caso.id


def test_rn303_ida_e_volta_de_todo_dispositivo_da_base() -> None:
    """Todo ID da base, escrito em cada forma da RN-202 com um apelido do diploma, volta ao ID."""
    for diploma in read_statutes(DIR_BASE):
        apelidos = statute_expressions(diploma.id)
        for i, d in enumerate(read_provisions(DIR_BASE, diploma.id)):
            apelido = apelidos[i % len(apelidos)]
            for forma in Form:
                cit, _ = write_citation(d.id, apelido, forma, spelled_out=bool(i % 2))
                (c,) = extract_by_rule(f"Veja {cit}.")
                assert c.span == cit, (d.id, forma)
                assert normalize_citation(c, today=HOJE).provision_id == d.id, (d.id, cit)


def test_rn305_ida_e_volta_do_t7() -> None:
    for diploma in read_statutes(DIR_BASE):
        for d in read_provisions(DIR_BASE, diploma.id):
            partes = d.id.split(":", 1)[1].split(".")
            if len(partes) != 2 or not (
                partes[1][:3] in ("inc", "par") and partes[1][3:].isdigit()
            ):
                continue
            # O ID dos diplomas da RN-102 (CC_1916) não é apelido: usa a primeira expressão.
            cit = write_t7(d.id, statute_expressions(diploma.id)[0])
            (c,) = extract_by_rule(f"Veja o {cit}.")
            n = normalize_citation(c, today=HOJE)
            assert n.impossible_hierarchy and n.alternative_reading_id == d.id, cit
