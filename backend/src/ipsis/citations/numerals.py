"""Numbers of provisions and years (RN-205, RN-302, RN-304)."""

import re
from datetime import date

_VALID_ROMAN = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_SYMBOLS = (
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


def legal_number(written: str) -> int:
    """RN-302: "1º" to "9º" are 1 to 9; the thousands dot is removed ("1.015" → 1015)."""
    return int(re.sub(r"[^\d]", "", written))


def from_roman(written: str) -> int | None:
    """RN-304: converts the Roman numeral to Arabic; None if the numeral is invalid."""
    r = written.upper()
    if not r or not _VALID_ROMAN.match(r):
        return None
    total = 0
    for i, c in enumerate(r):
        v = _VALUES[c]
        total += -v if i + 1 < len(r) and _VALUES[r[i + 1]] > v else v
    return total


def to_roman(n: int) -> str:
    """Inverse of `from_roman` (to write the expanded items of a range, RN-203)."""
    if n <= 0:
        raise ValueError(n)
    parts = []
    for value, symbol in _SYMBOLS:
        q, n = divmod(n, value)
        parts.append(symbol * q)
    return "".join(parts)


def full_year(written: str, today: date) -> int:
    """RN-205: "aa" becomes 20aa when aa ≤ (current year mod 100); otherwise, 19aa."""
    if len(written) != 2:
        return int(written)
    aa = int(written)
    return 2000 + aa if aa <= today.year % 100 else 1900 + aa


# --- Numbers written in a span (guard of the LLM extraction, RN-208) ----------------------------

_SPELLED_OUT = {
    "um": 1, "uma": 1, "primeiro": 1, "primeira": 1,
    "dois": 2, "duas": 2, "segundo": 2, "segunda": 2,
    "tres": 3, "terceiro": 3, "terceira": 3,
    "quatro": 4, "quarto": 4, "quarta": 4,
    "cinco": 5, "quinto": 5, "quinta": 5,
    "seis": 6, "sexto": 6, "sexta": 6,
    "sete": 7, "setimo": 7, "setima": 7,
    "oito": 8, "oitavo": 8, "oitava": 8,
    "nove": 9, "nono": 9, "nona": 9,
    "dez": 10, "decimo": 10, "decima": 10,
    "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
    "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
    "vinte": 20, "vigesimo": 20, "vigesima": 20,
    "trinta": 30, "trigesimo": 30, "trigesima": 30,
    "quarenta": 40, "quadragesimo": 40, "quadragesima": 40,
    "cinquenta": 50, "quinquagesimo": 50, "quinquagesima": 50,
    "sessenta": 60, "sexagesimo": 60, "sexagesima": 60,
    "setenta": 70, "septuagesimo": 70, "septuagesima": 70,
    "oitenta": 80, "octogesimo": 80, "octogesima": 80,
    "noventa": 90, "nonagesimo": 90, "nonagesima": 90,
    "cem": 100, "cento": 100, "centesimo": 100, "centesima": 100,
    "duzentos": 200, "ducentesimo": 200, "trezentos": 300, "trecentesimo": 300,
    "quatrocentos": 400, "quadringentesimo": 400, "quinhentos": 500, "quingentesimo": 500,
    "seiscentos": 600, "sexcentesimo": 600, "setecentos": 700, "septingentesimo": 700,
    "oitocentos": 800, "octingentesimo": 800, "novecentos": 900, "nongentesimo": 900,
}  # fmt: skip
_THOUSAND = {"mil", "milesimo", "milesima"}
_WORD = re.compile(r"\w+")


def written_numbers(original: str, folded: str) -> set[int]:
    """Numbers that appear in a span: in digits (with a thousands dot), in uppercase Roman
    numerals and spelled out, cardinal or ordinal ("mil e quinze", "vigésimo primeiro").
    `folded` is the span in lowercase and without accents."""
    out = {legal_number(m[0]) for m in re.finditer(r"\d{1,3}(?:\.\d{3})+|\d+", folded)}
    for m in re.finditer(r"\b[IVXLCDM]+\b", original):
        n = from_roman(m[0])
        if n is not None:
            out.add(n)
    total = current = 0
    as_number = False
    for m in _WORD.finditer(folded):
        w = m[0]
        if w in _SPELLED_OUT:
            current += _SPELLED_OUT[w]
            as_number = True
        elif w in _THOUSAND:
            total += (current or 1) * 1000
            current = 0
            as_number = True
        elif w == "e" and as_number:
            continue
        else:
            if as_number:
                out.add(total + current)
            total = current = 0
            as_number = False
    if as_number:
        out.add(total + current)
    return out
