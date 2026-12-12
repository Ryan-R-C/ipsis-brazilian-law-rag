"""Extraction and normalization against the base and the test set (RN-202, RN-303, RN-804)."""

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

from .conftest import BASE_DIR

TODAY_DATE = date(2026, 12, 1)


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return read_cases(CASES_FILE)


def test_rn804_extraction_recall_on_the_injected_set(cases: list[Case]) -> None:
    """Each case has one citation: extraction finds exactly it, with the gold quoted text, and
    normalization reaches the provision the written citation points to."""
    for case in cases:
        (gold,) = case.citations
        (c,) = extract_by_rule(case.text)
        assert (c.start, c.end, c.span) == (gold.start, gold.end, gold.span), case.id
        assert c.quoted_text == gold.quoted_text, case.id
        n = normalize_citation(c, today=TODAY_DATE)
        if case.transformation is Transformation.T9:
            assert n.statute_id is None and n.norm is None and not n.unknown_alias
            assert n.path == (gold.cited_provision or "").split(":", 1)[1], case.id
        elif case.transformation in (Transformation.T1, Transformation.FORA_DA_BASE):
            urn = (case.evidence or {})["urn"]
            year, number = urn.rsplit(":", 1)[1].split(";")
            assert n.norm == WrittenNorm(StatuteType.LAW, int(number), int(year)), case.id
            assert n.statute_id is None and n.path == "art1", case.id
        else:
            assert n.provision_id == gold.cited_provision, case.id
            assert n.impossible_hierarchy is (case.transformation is Transformation.T7), case.id
            if n.impossible_hierarchy:
                assert n.alternative_reading_id == gold.correct_provision, case.id


def test_rn303_round_trip_of_every_base_provision() -> None:
    """Every base ID, written in each RN-202 form with a statute alias, maps back to the ID."""
    for statute in read_statutes(BASE_DIR):
        aliases = statute_expressions(statute.id)
        for i, d in enumerate(read_provisions(BASE_DIR, statute.id)):
            alias = aliases[i % len(aliases)]
            for form in Form:
                cit, _ = write_citation(d.id, alias, form, spelled_out=bool(i % 2))
                (c,) = extract_by_rule(f"Veja {cit}.")
                assert c.span == cit, (d.id, form)
                assert normalize_citation(c, today=TODAY_DATE).provision_id == d.id, (d.id, cit)


def test_rn305_t7_round_trip() -> None:
    for statute in read_statutes(BASE_DIR):
        for d in read_provisions(BASE_DIR, statute.id):
            parts = d.id.split(":", 1)[1].split(".")
            if len(parts) != 2 or not (parts[1][:3] in ("inc", "par") and parts[1][3:].isdigit()):
                continue
            # The ID of the RN-102 statutes (CC_1916) is not an alias: use the first expression.
            cit = write_t7(d.id, statute_expressions(statute.id)[0])
            (c,) = extract_by_rule(f"Veja o {cit}.")
            n = normalize_citation(c, today=TODAY_DATE)
            assert n.impossible_hierarchy and n.alternative_reading_id == d.id, cit
