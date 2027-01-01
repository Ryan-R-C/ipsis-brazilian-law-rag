"""RN-301 to RN-305: citation normalization."""

from datetime import date

import pytest

from ipsis.base.files import read_statutes
from ipsis.base.rn_statutes import RN_STATUTES
from ipsis.citations.normalization import NormalizedCitation, WrittenNorm, normalize_citation
from ipsis.citations.writing import write_id
from ipsis.domain import Citation, CitationType, ExtractionMethod, StatuteType
from ipsis.validator.index import BaseIndex

from .conftest import BASE_DIR

TODAY_DATE = date(2026, 12, 1)


def norm(statute: str | None, provision: str | None = "art. 1º") -> NormalizedCitation:
    type_ = CitationType.SPECIFIC if provision else CitationType.GENERIC
    c = Citation(0, 1, "x", type_, statute, provision, None, ExtractionMethod.RULE)
    return normalize_citation(c, today=TODAY_DATE)


def test_rn301_rn_statutes_match_the_base() -> None:
    rn = {d.id: d for d in RN_STATUTES}
    for d in read_statutes(BASE_DIR):
        assert (rn[d.id].type, rn[d.id].number, rn[d.id].year) == (
            d.type,
            d.number,
            d.enacted_on.year,
        )


@pytest.mark.parametrize(
    ("written", "expected"),
    [("CC", "CC"), ("Código  civil", "CC"), ("CODIGO CIVIL", "CC"), ("CPC/73", "CPC_1973")],
)
def test_rn301_resolves_by_the_dictionary(written: str, expected: str) -> None:
    assert norm(written).statute_id == expected


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Lei 13.709/2018", "LGPD"),
        ("Lei nº 13.709, de 14 de agosto de 2018", "LGPD"),
        ("Lei 8.078/90", "CDC"),
        ("DL 5.452/43", "CLT"),
        ("Decreto-Lei nº 2.848/1940", "CP"),
    ],
)
def test_rn301_resolves_by_type_number_and_year(written: str, expected: str) -> None:
    n = norm(written)
    assert (n.statute_id, n.unknown_alias) == (expected, False)


def test_rn301_norm_outside_the_rn_stays_by_number() -> None:
    n = norm("Lei nº 10.406/2003")
    assert n.statute_id is None
    assert n.norm == WrittenNorm(StatuteType.LAW, 10406, 2003)
    n = norm("Lei Complementar nº 95/98")
    assert n.norm == WrittenNorm(StatuteType.COMPLEMENTARY_LAW, 95, 1998)


def test_rn301_law_without_year_resolves_if_unique_in_the_rn() -> None:
    assert norm("Lei 13.709").statute_id == "LGPD"
    n = norm("Lei 9.999")
    assert (n.statute_id, n.norm, n.possible_statutes) == (
        None,
        WrittenNorm(StatuteType.LAW, 9999, None),
        (),
    )
    assert norm("Decreto-Lei 10.406").statute_id is None  # different type


@pytest.mark.parametrize("written", ["Estatuto do Idoso", "CPC/1939", "Decreto nº 9.580/2018"])
def test_rn301_alias_outside_the_dictionary_does_not_resolve(written: str) -> None:
    n = norm(written)
    assert (n.statute_id, n.norm, n.unknown_alias) == (None, None, True)


@pytest.mark.parametrize(
    ("provision", "path"),
    [
        ("art. 5º", "art5"),
        ("artigo 1.015", "art1015"),
        ("art. 1.071-A", "art1071A"),
        ("art. 5º-a", "art5A"),
        ("art. 5º, LXXVIII", "art5.inc78"),
        ("inciso LXXVIII do art. 5º", "art5.inc78"),
        ("art. 5º, § 1º, I", "art5.par1.inc1"),
        ("art. 927, parágrafo único", "art927.parunico"),
        ("caput do art. 5º", "art5.cpt"),
        ("inciso I do caput do art. 5º", "art5.inc1"),
        ("alínea “a” do inciso I do art. 3º", "art3.inc1.alia"),
        ("inciso I-A do art. 3º", "art3.inc1A"),
        ("§ 2º-B do art. 3º", "art3.par2B"),
    ],
)
def test_rn302_rn303_canonical_id(provision: str, path: str) -> None:
    n = norm("CF", provision)
    assert (n.path, n.provision_id) == (path, f"CF:{path}")
    assert not n.impossible_hierarchy and not n.invalid_roman


@pytest.mark.parametrize("provision", ["inciso IIII do art. 5º", "art. 5º, VX"])
def test_rn304_invalid_roman(provision: str) -> None:
    n = norm("CF", provision)
    assert n.invalid_roman and n.provision_id is None


@pytest.mark.parametrize(
    ("provision", "written", "alternative"),
    [
        ("§ LXXVIII do art. 5º", "art5.par78", "art5.inc78"),
        ("art. 5º, § II", "art5.par2", "art5.inc2"),
        ("inciso 3 do art. 5º", "art5.inc3", "art5.par3"),
        ("alínea a do inciso 2º do art. 5º", "art5.inc2.alia", "art5.par2.alia"),
    ],
)
def test_rn305_impossible_hierarchy(provision: str, written: str, alternative: str) -> None:
    n = norm("CF", provision)
    assert n.impossible_hierarchy
    assert (n.provision_id, n.alternative_reading_id) == (f"CF:{written}", f"CF:{alternative}")


def test_rn207_generic_has_no_provision() -> None:
    n = norm("CC", None)
    assert (n.statute_id, n.path, n.provision_id) == ("CC", None, None)


# --- Surviving mutants of RN-2xx/RN-3xx ---


def test_rn301_lc_is_a_complementary_law() -> None:
    """RN-301: "tipo + número + ano". "LC" is the form RN-302 itself uses ("LC 95/1998")."""
    n = norm("LC 95/1998")
    assert (n.norm, n.unknown_alias) == (
        WrittenNorm(StatuteType.COMPLEMENTARY_LAW, 95, 1998),
        False,
    )


@pytest.mark.parametrize(
    ("provision_id", "written"),
    [
        ("CC:art9", "art. 9º do CC"),
        ("CC:art10", "art. 10 do CC"),
        ("CF:art37.par9", "§ 9º do art. 37 da CF"),
        ("CF:art37.par10", "§ 10 do art. 37 da CF"),
    ],
)
def test_rn302_written_numbers_are_ordinal_up_to_the_ninth(
    base_index: BaseIndex, provision_id: str, written: str
) -> None:
    """RN-302: "numeração ordinal até o nono e cardinal a partir do décimo", in the text a
    correction writes."""
    assert provision_id in base_index.provisions
    assert write_id(provision_id) == written


def test_rn304_invalid_roman_in_a_paragraph() -> None:
    """RN-304: "Um romano inválido torna a normalização impossível e a citação recebe T2", also
    where the numeral is written after "§" (RN-305)."""
    n = norm("CF", "§ IIII do art. 5º")
    assert (n.invalid_roman, n.path, n.alternative_path) == (True, None, None)
