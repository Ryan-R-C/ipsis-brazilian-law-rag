"""RN-205, RN-302 e RN-304: números, romanos e anos."""

from datetime import date

import pytest

from ipsis.citations.numeros import ano_completo, de_romano, numero_legal, para_romano

HOJE = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [("1º", 1), ("9º", 9), ("1°", 1), ("10", 10), ("1.015", 1015), ("2.046", 2046), ("7", 7)],
)
def test_rn302_ordinal_e_milhar(escrito: str, esperado: int) -> None:
    assert numero_legal(escrito) == esperado


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [("I", 1), ("IV", 4), ("IX", 9), ("XL", 40), ("LXXVIII", 78), ("xii", 12), ("MCMXC", 1990)],
)
def test_rn304_romano_valido(escrito: str, esperado: int) -> None:
    assert de_romano(escrito) == esperado
    assert para_romano(esperado) == escrito.upper()


@pytest.mark.parametrize("escrito", ["IIII", "VX", "IC", "IL", "VV", "XXXX", "", "IIV"])
def test_rn304_romano_invalido(escrito: str) -> None:
    assert de_romano(escrito) is None


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [("90", 1990), ("02", 2002), ("26", 2026), ("27", 1927), ("1990", 1990), ("2015", 2015)],
)
def test_rn205_ano_com_dois_digitos(escrito: str, esperado: int) -> None:
    assert ano_completo(escrito, HOJE) == esperado
