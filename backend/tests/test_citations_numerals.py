"""RN-205, RN-302 and RN-304: numbers, Roman numerals and years."""

from datetime import date

import pytest

from ipsis.citations.numerals import from_roman, full_year, legal_number, to_roman

TODAY_DATE = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("written", "expected"),
    [("1º", 1), ("9º", 9), ("1°", 1), ("10", 10), ("1.015", 1015), ("2.046", 2046), ("7", 7)],
)
def test_rn302_ordinal_and_thousands(written: str, expected: int) -> None:
    assert legal_number(written) == expected


@pytest.mark.parametrize(
    ("written", "expected"),
    [("I", 1), ("IV", 4), ("IX", 9), ("XL", 40), ("LXXVIII", 78), ("xii", 12), ("MCMXC", 1990)],
)
def test_rn304_valid_roman(written: str, expected: int) -> None:
    assert from_roman(written) == expected
    assert to_roman(expected) == written.upper()


@pytest.mark.parametrize("written", ["IIII", "VX", "IC", "IL", "VV", "XXXX", "", "IIV"])
def test_rn304_invalid_roman(written: str) -> None:
    assert from_roman(written) is None


@pytest.mark.parametrize(
    ("written", "expected"),
    [("90", 1990), ("02", 2002), ("26", 2026), ("27", 1927), ("1990", 1990), ("2015", 2015)],
)
def test_rn205_two_digit_year(written: str, expected: int) -> None:
    assert full_year(written, TODAY_DATE) == expected
