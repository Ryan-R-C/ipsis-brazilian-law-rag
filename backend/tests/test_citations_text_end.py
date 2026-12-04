"""A provision reference at the very end of the text, followed only by whitespace, used to raise
IndexError while looking for a statute after it, and `/api/verificar` answered 500."""

import pytest

from ipsis.citations.extracao import extrair_por_regra


@pytest.mark.parametrize("text", ["art. 5º ", "Veja o art. 5 ", "art. 5º, I, ", "CF, art. 5º "])
def test_rn202_reference_at_text_end_with_trailing_space(text: str) -> None:
    assert extrair_por_regra(text) == extrair_por_regra(text.rstrip())
