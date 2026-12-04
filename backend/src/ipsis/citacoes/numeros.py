"""Números de dispositivos e anos (RN-205, RN-302, RN-304)."""

import re
from datetime import date

_ROMANO_VALIDO = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALORES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_SIMBOLOS = (
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
)


def numero_legal(escrito: str) -> int:
    """RN-302: "1º" a "9º" valem 1 a 9; o ponto de milhar é removido ("1.015" → 1015)."""
    return int(re.sub(r"[^\d]", "", escrito))


def de_romano(escrito: str) -> int | None:
    """RN-304: converte o romano para arábico; None se o romano for inválido."""
    r = escrito.upper()
    if not r or not _ROMANO_VALIDO.match(r):
        return None
    total = 0
    for i, c in enumerate(r):
        v = _VALORES[c]
        total += -v if i + 1 < len(r) and _VALORES[r[i + 1]] > v else v
    return total


def para_romano(n: int) -> str:
    """Inverso de `de_romano` (para escrever itens expandidos de intervalo, RN-203)."""
    if n <= 0:
        raise ValueError(n)
    partes = []
    for valor, simbolo in _SIMBOLOS:
        q, n = divmod(n, valor)
        partes.append(simbolo * q)
    return "".join(partes)


def ano_completo(escrito: str, hoje: date) -> int:
    """RN-205: "aa" vira 20aa quando aa ≤ (ano atual mod 100); caso contrário, 19aa."""
    if len(escrito) != 2:
        return int(escrito)
    aa = int(escrito)
    return 2000 + aa if aa <= hoje.year % 100 else 1900 + aa
