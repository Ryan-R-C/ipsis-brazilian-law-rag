"""From the canonical ID (RN-303) to the written citation, for the `novo` of corrections (RN-502).

Descending form ("inciso LXXVIII do art. 5º da CF"), which the extraction reads back to the same ID.
"""

import re

from ipsis.citations.numerals import to_roman

_SEGMENT = re.compile(r"(art|par|inc|ali|item)(\d+|unico|[a-z])([A-Z]?)$")
_FEMININE = {"CF", "CLT", "LGPD"}
# The ID of the RN-102 statutes is not an RN-110 alias; the written form uses one that is.
_WRITTEN_FORM = {"CC_1916": "CC/1916", "CPC_1973": "CPC/1973"}


def _number(n: int) -> str:
    """RN-302: ordinal up to the ninth, cardinal with a thousands dot after that."""
    return f"{n}º" if n < 10 else f"{n:,}".replace(",", ".")


def write_id(provision_id: str) -> str:
    """RN-303 → written form: "§ 4º do art. 745 do CPC"."""
    statute, path = provision_id.split(":", 1)
    parts: list[str] = []
    segments = path.split(".")
    for i, seg in enumerate(segments):
        if seg == "cpt":
            if i == len(segments) - 1:
                parts.append("caput")
            continue
        m = _SEGMENT.match(seg)
        if m is None:
            raise ValueError(provision_id)
        level, value, letter = m[1], m[2], m[3]
        suf = f"-{letter}" if letter else ""
        if level == "art":
            parts.append(f"art. {_number(int(value))}{suf}")
        elif level == "par":
            parts.append("parágrafo único" if value == "unico" else f"§ {_number(int(value))}{suf}")
        elif level == "inc":
            parts.append(f"inciso {to_roman(int(value))}{suf}")
        elif level == "ali":
            parts.append(f"alínea {value}")
        else:
            parts.append(f"item {int(value)}")
    preposition = "da" if statute in _FEMININE else "do"
    return " do ".join(reversed(parts)) + f" {preposition} {_WRITTEN_FORM.get(statute, statute)}"
