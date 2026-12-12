"""Citation writing by the generator (RN-202, RN-302 and RN-303).

The IDs here only exercise the form; no law text is used.
"""

import pytest

from evaluation.generator.writing import (
    Form,
    alias_gender,
    legal_number,
    roman,
    write_citation,
    write_provision,
    write_t7,
)


@pytest.mark.parametrize(
    ("n", "expected"),
    [(1, "1º"), (9, "9º"), (10, "10"), (1015, "1.015"), (2046, "2.046")],
)
def test_rn302_ordinal_up_to_nine_and_thousands_dot(n: int, expected: str) -> None:
    assert legal_number(n) == expected


@pytest.mark.parametrize(("n", "expected"), [(1, "I"), (4, "IV"), (9, "IX"), (78, "LXXVIII")])
def test_rn304_roman(n: int, expected: str) -> None:
    assert roman(n) == expected


@pytest.mark.parametrize(
    ("id_", "form", "expected", "gender"),
    [
        ("X:art186", Form.DESCENDING, "art. 186", "m"),
        ("X:art1015", Form.DESCENDING, "art. 1.015", "m"),
        ("X:art206A", Form.DESCENDING, "art. 206-A", "m"),
        ("X:art5.inc78", Form.COMMA, "art. 5º, LXXVIII", "m"),
        ("X:art5.inc78", Form.DESCENDING, "inciso LXXVIII do art. 5º", "m"),
        ("X:art5.par1", Form.DESCENDING, "§ 1º do art. 5º", "m"),
        ("X:art5.par3A", Form.COMMA, "art. 5º, § 3º-A", "m"),
        ("X:art9.parunico", Form.COMMA, "art. 9º, parágrafo único", "m"),
        ("X:art9.parunico", Form.DESCENDING, "parágrafo único do art. 9º", "m"),
        ("X:art1.inc5A", Form.COMMA, "art. 1º, V-A", "m"),
        ("X:art7.inc1.alia", Form.DESCENDING, "alínea a do inciso I do art. 7º", "f"),
        ("X:art7.inc1.alia", Form.COMMA, "alínea a do inciso I do art. 7º", "f"),
        ("X:art7.par2.inc3", Form.DESCENDING, "inciso III do § 2º do art. 7º", "m"),
    ],
)
def test_rn202_id_written_in_the_recognized_forms(
    id_: str, form: Form, expected: str, gender: str
) -> None:
    assert write_provision(id_, form) == (expected, gender)


def test_rn202_article_spelled_out() -> None:
    assert write_provision("X:art186", Form.DESCENDING, spelled_out=True) == (
        "artigo 186",
        "m",
    )


@pytest.mark.parametrize(
    ("alias", "gender"),
    [
        ("CF/88", "f"),
        ("Constituição", "f"),
        ("Carta Magna", "f"),
        ("LGPD", "f"),
        ("CLT", "f"),
        ("CC", "m"),
        ("Código de Processo Civil", "m"),
        ("NCPC", "m"),
        ("ECA", "m"),
    ],
)
def test_alias_gender(alias: str, gender: str) -> None:
    assert alias_gender(alias) == gender


def test_rn202_citation_article_plus_statute() -> None:
    assert write_citation("X:art186", "CC", Form.DESCENDING) == ("art. 186 do CC", "m")
    assert write_citation("X:art5.inc78", "CF", Form.COMMA) == (
        "art. 5º, LXXVIII, da CF",
        "m",
    )


def test_rn202_citation_statute_plus_article() -> None:
    assert write_citation("X:art5", "CF/88", Form.STATUTE_FIRST) == ("CF/88, art. 5º", "f")


def test_rn204_citation_without_statute() -> None:
    assert write_citation("X:art186", None, Form.DESCENDING) == ("art. 186", "m")


def test_rn305_t7_writing() -> None:
    assert write_t7("X:art5.inc78", "CF") == "§ LXXVIII do art. 5º da CF"
    assert write_t7("X:art10.par2", "CC") == "inciso 2 do art. 10 do CC"
