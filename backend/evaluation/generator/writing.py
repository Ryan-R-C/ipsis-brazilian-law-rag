"""Writes citations from the canonical ID (the inverse of normalization, RN-202, RN-302, RN-303).

The generator writes citations in the forms that rule-based extraction has to recognize.
"""

import re
from enum import StrEnum

from ipsis.base.aliases import normalize_name

_SEGMENT = re.compile(
    r"^(?:art(?P<art>\d+)(?P<art_l>[A-Z]*)"
    r"|par(?:(?P<par>\d+)(?P<par_l>[A-Z]*)|(?P<unico>unico))"
    r"|inc(?P<inc>\d+)(?P<inc_l>[A-Z]*)"
    r"|ali(?P<ali>[a-z])"
    r"|item(?P<item>\d+))$"
)

_ROMAN_NUMERALS = (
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

# RN-110: feminine aliases ("da CF", "da LGPD", "da CLT"); the others are masculine.
_FEMININE = ("cf", "crfb", "constituicao", "carta", "lgpd", "lei", "consolidacao", "clt")


class Form(StrEnum):
    """The forms of RN-202."""

    DESCENDING = "DESCENDENTE"  # "inciso II do art. 1º do CC", "art. 186 do CC"
    COMMA = "VIRGULA"  # "art. 5º, LXXVIII, da CF", "art. N, parágrafo único, do CC"
    STATUTE_FIRST = "DIPLOMA_PRIMEIRO"  # "CF/88, art. 5º"


def legal_number(n: int) -> str:
    """RN-302: ordinal from 1 to 9, cardinal from 10 on, with a thousands dot."""
    return f"{n}º" if n <= 9 else f"{n:,}".replace(",", ".")


def roman(n: int) -> str:
    """RN-304: a clause in Roman numerals."""
    if n <= 0:
        raise ValueError(n)
    parts = []
    for value, symbol in _ROMAN_NUMERALS:
        q, n = divmod(n, value)
        parts.append(symbol * q)
    return "".join(parts)


def _suffix(letter: str) -> str:
    return f"-{letter}" if letter else ""


def segments(provision_id: str) -> list[re.Match[str]]:
    """Segments of the canonical ID (RN-303); an error if any is not recognized."""
    _, path = provision_id.split(":", 1)
    result = []
    for seg in path.split("."):
        m = _SEGMENT.match(seg)
        if m is None:
            raise ValueError(f"unknown segment in {provision_id!r}: {seg!r}")
        result.append(m)
    if not result or result[0]["art"] is None:
        raise ValueError(f"ID without an article: {provision_id!r}")
    return result


def _name(m: re.Match[str], *, spelled_out: bool, with_word: bool) -> str:
    if m["art"] is not None:
        label = "artigo" if spelled_out else "art."
        return f"{label} {legal_number(int(m['art']))}{_suffix(m['art_l'])}"
    if m["unico"]:
        return "parágrafo único"
    if m["par"] is not None:
        return f"§ {legal_number(int(m['par']))}{_suffix(m['par_l'])}"
    if m["inc"] is not None:
        r = f"{roman(int(m['inc']))}{_suffix(m['inc_l'])}"
        return f"inciso {r}" if with_word else r
    if m["ali"] is not None:
        return f"alínea {m['ali']}"
    return f"item {m['item']}"


def write_provision(provision_id: str, form: Form, *, spelled_out: bool = False) -> tuple[str, str]:
    """Writes the provision without the statute. Returns (text, gender of the first term:
    'm'/'f').

    In the COMMA form, subclauses and items are written in the DESCENDING form.
    """
    segs = segments(provision_id)
    deepest = segs[-1]
    feminine = deepest["ali"] is not None
    gender = "f" if feminine else "m"
    uses_comma = form is not Form.DESCENDING and deepest["ali"] is None and not deepest["item"]
    if uses_comma:
        parts = [_name(s, spelled_out=spelled_out, with_word=False) for s in segs]
        return ", ".join(parts), gender
    parts = [_name(s, spelled_out=spelled_out, with_word=True) for s in reversed(segs)]
    return " do ".join(parts), gender


def alias_gender(alias: str) -> str:
    """Grammatical gender of the alias (RN-110), for "do CC" / "da CF"."""
    n = normalize_name(alias)
    return (
        "f"
        if any(n == p or n.startswith(p + " ") or n.startswith(p + "/") for p in _FEMININE)
        else "m"
    )


def _of(gender: str) -> str:
    return "da" if gender == "f" else "do"


def write_citation(
    provision_id: str, alias: str | None, form: Form, *, spelled_out: bool = False
) -> tuple[str, str]:
    """The full citation (RN-202). Without an alias, only the provision (RN-204).

    Returns (citation, gender of the first term).
    """
    provision, gender = write_provision(provision_id, form, spelled_out=spelled_out)
    if alias is None:
        return provision, gender
    if form is Form.STATUTE_FIRST:
        return f"{alias}, {provision}", alias_gender(alias)
    of = _of(alias_gender(alias))
    if "," in provision:
        return f"{provision}, {of} {alias}", gender
    return f"{provision} {of} {alias}", gender


def write_t7(provision_id: str, alias: str) -> str:
    """RN-305 and RN-803 (T7): a clause written as a Roman paragraph, or a paragraph as an
    Arabic clause.

    Accepts only a numbered clause or paragraph that is a direct child of the article.
    """
    segs = segments(provision_id)
    if len(segs) != 2:
        raise ValueError(f"T7 only for a direct child of the article: {provision_id!r}")
    art, child = segs
    article = _name(art, spelled_out=False, with_word=True)
    if child["inc"] is not None and not child["inc_l"]:
        wrong = f"§ {roman(int(child['inc']))}"
    elif child["par"] is not None and not child["par_l"]:
        wrong = f"inciso {int(child['par'])}"
    else:
        raise ValueError(f"T7 only for a numbered clause or paragraph: {provision_id!r}")
    return f"{wrong} do {article} {_of(alias_gender(alias))} {alias}"
