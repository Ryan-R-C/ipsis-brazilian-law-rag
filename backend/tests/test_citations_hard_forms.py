"""RN-202 to RN-206 and RN-301 to RN-305: harder citation forms in extraction and normalization.

The texts use only the form of the citations and neutral sentences; no law text. The provisions
cited are checked against the versioned base.
"""

from datetime import date

import pytest

from ipsis.citations.extraction import extract_by_rule
from ipsis.citations.normalization import NormalizedCitation, WrittenNorm, normalize_citation
from ipsis.config import Config
from ipsis.domain import Citation, CitationType, StatuteType
from ipsis.validator.index import BaseIndex

TODAY = date(2026, 12, 1)
MAX_RANGE = Config().max_range


def extract(text: str) -> list[Citation]:
    return extract_by_rule(text, max_range=MAX_RANGE)


def normalized(text: str) -> list[NormalizedCitation]:
    return [normalize_citation(c, today=TODAY) for c in extract(text)]


def ids(text: str) -> list[str | None]:
    return [n.provision_id for n in normalized(text)]


def assert_in_base(index: BaseIndex, *provision_ids: str) -> None:
    missing = [i for i in provision_ids if i not in index.provisions]
    assert not missing, missing


@pytest.mark.parametrize(
    "text",
    ["Veja o art. 6º da Lei n. 8.078/90.", "Veja o art. 6º da Lei n° 8.078/1990."],
)
def test_rn202_law_number_abbreviation_spellings(base_index: BaseIndex, text: str) -> None:
    """RN-202 (law by number) and RN-301 (type + number + year)."""
    assert_in_base(base_index, "CDC:art6")
    assert ids(text) == ["CDC:art6"]


def test_rn301_long_form_decree_law_with_date(base_index: BaseIndex) -> None:
    assert_in_base(base_index, "CLT:art2")
    assert base_index.statutes["CLT"].enacted_on == date(1943, 5, 1)
    text = "Veja o art. 2º do Decreto-Lei nº 5.452, de 1º de maio de 1943."
    assert len(extract(text)) == 1
    assert ids(text) == ["CLT:art2"]


def test_rn203_subclause_range(base_index: BaseIndex) -> None:
    expected = [f"CP:art7.inc1.ali{letter}" for letter in "abc"]
    assert_in_base(base_index, *expected)
    text = "Veja as alíneas a a c do inciso I do art. 7º do CP."
    assert ids(text) == expected


@pytest.mark.parametrize(("extra", "expanded"), [(0, True), (1, False)])
def test_rn203_range_one_above_maximum(base_index: BaseIndex, extra: int, expanded: bool) -> None:
    """A range with MAX_INTERVALO provisions is expanded; with one more, only the two ends."""
    last = MAX_RANGE + extra
    expected = [f"CC:art{n}" for n in (range(1, last + 1) if expanded else (1, last))]
    assert_in_base(base_index, *expected)
    assert ids(f"Veja os arts. 1º a {last} do CC.") == expected


def test_rn203_list_of_items(base_index: BaseIndex) -> None:
    expected = ["CLT:art678.inc1.alib.item1", "CLT:art678.inc1.alib.item2"]
    assert_in_base(base_index, *expected)
    text = "Veja os itens 1 e 2 da alínea b do inciso I do art. 678 da CLT."
    assert ids(text) == expected


def test_rn304_invalid_roman_from_extraction(base_index: BaseIndex) -> None:
    assert_in_base(base_index, "CF:art5")
    text = "Veja o art. 5º, IIII, da CF."
    (n,) = normalized(text)
    assert n.citation.type is CitationType.SPECIFIC
    assert (n.statute_id, n.invalid_roman, n.provision_id) == ("CF", True, None)


@pytest.mark.parametrize(
    "text",
    [
        "Veja o art. 5º, § 1º-A, inciso II-A, da CF.",
        "Veja o inciso II-a do § 1º-a do art. 5º da CF.",
    ],
)
def test_rn302_suffixes_on_paragraph_and_clause(base_index: BaseIndex, text: str) -> None:
    """Suffixes are kept in uppercase. Only the article is in the base: normalization does not
    require the full ID to exist."""
    assert_in_base(base_index, "CF:art5")
    assert ids(text) == ["CF:art5.par1A.inc2A"]


def test_rn206_quoted_text_with_lower_level_before_article(base_index: BaseIndex) -> None:
    assert_in_base(base_index, "CC:art4.inc2")
    text = "Veja o inciso II do art. 4º do CC, que diz: “frase qualquer”."
    (c,) = extract(text)
    assert normalize_citation(c, today=TODAY).provision_id == "CC:art4.inc2"
    assert c.quoted_text == "frase qualquer"
    assert c.quoted_text_start is not None and c.quoted_text_end is not None
    assert text[c.quoted_text_start : c.quoted_text_end] == "frase qualquer"


@pytest.mark.parametrize(("written_year", "year"), [("26", 2026), ("27", 1927)])
def test_rn205_two_digit_year_in_a_citation(written_year: str, year: int) -> None:
    """The law number is a form only; it is none of the statutes of RN-101/102."""
    (n,) = normalized(f"Veja o art. 1º da Lei 9.999/{written_year}.")
    assert n.norm == WrittenNorm(StatuteType.LAW, 9999, year)
    assert (n.statute_id, n.path) == (None, "art1")
