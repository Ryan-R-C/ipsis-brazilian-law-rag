"""Labels of the provisions (RN-303): level, canonical ID segment and the text after the label.

Also the source label variants that the converter has to recognize or refuse: the "l" in place
of "I" in a Roman numeral, the double suffix outside RN-303, and the collective labels ("§§ 4º e
5º", "Arts. 10 a 12").
"""

import re
from dataclasses import dataclass

from ipsis.domain import NivelDispositivo
from ipsis.ingestion.common import romano_para_int
from ipsis.ingestion.planalto_html.annotations import (
    REPEALED_MARK,
    VETOED_MARK,
    annotation_kind,
    ler_anotacoes,
)

_ORD = r"(?:\s*\.?\s*[º°ª]|\s*o\b)?"  # "1º", "1°", "4.°" and "6 o" (ordinal in a separate <sup>)
# Suffix glued to the hyphen ("5º-A", "§ 1 o -A") or to the number ("Art. 401A", CLT); "Art. 557
# - O relator" has no suffix.
_SUF = r"(?:\s*-([A-Z]{1,2})\b|(?<=\d)([A-Z]{1,2})\b)?"
_SEP = r"\s*[.:\-–—]?\s*"
_LABELS: tuple[tuple[NivelDispositivo, re.Pattern[str]], ...] = (
    (
        NivelDispositivo.ARTIGO,
        re.compile(
            r"^Art(?:igo)?\.?\s*(?:\.\s*)?(\d{1,3}(?:\.\d{3})+|\d+)(?![\d.]\d)" + _ORD + _SUF + _SEP
        ),
    ),
    (
        NivelDispositivo.PARAGRAFO,
        re.compile(r"^(?:§\.?\s*(\d+)" + _ORD + _SUF + r"|(?i:par[áa]grafo\s+[úu]nico))" + _SEP),
    ),
    (
        NivelDispositivo.INCISO,
        re.compile(r"^([IVXLCDM]+)" + _SUF + r"\s*(?:[-–—]|\.(?=\s)|\.(?=[A-ZÀ-Ý]))\s*"),
    ),
    (NivelDispositivo.ALINEA, re.compile(r"^([a-z])" + _SUF + r"\s*\)\s*")),
    (NivelDispositivo.ITEM, re.compile(r"^(\d+)" + _SUF + r"\s*[.)\-–—]\s+")),
)


@dataclass(frozen=True, slots=True)
class Rotulo:
    nivel: NivelDispositivo
    segmento: str
    ordem: tuple[int, str]  # to check the sequence of the articles
    rotulo: str
    resto: str


def ler_rotulo(texto: str) -> Rotulo | None:
    """RN-303: level, segment of the canonical ID and the text after the label."""
    for level, pattern in _LABELS:
        m = pattern.match(texto)
        if not m:
            continue
        label, rest = texto[: m.end()].strip(), texto[m.end() :]
        suffix = next((g for g in m.groups()[1:] if g), "").upper()
        if level is NivelDispositivo.ARTIGO:
            n = int(m.group(1).replace(".", ""))
            return Rotulo(level, f"art{n}{suffix}", (n, suffix), label, rest)
        if level is NivelDispositivo.PARAGRAFO:
            if m.group(1) is None:
                return Rotulo(level, "parunico", (0, ""), label, rest)
            n = int(m.group(1))
            return Rotulo(level, f"par{n}{suffix}", (n, suffix), label, rest)
        if level is NivelDispositivo.INCISO:
            roman = romano_para_int(m.group(1))
            if roman is None:
                return None
            return Rotulo(level, f"inc{roman}{suffix}", (roman, suffix), label, rest)
        if level is NivelDispositivo.ALINEA:
            letter = m.group(1)
            return Rotulo(level, f"ali{letter}{suffix}", (ord(letter), suffix), label, rest)
        n = int(m.group(1))
        return Rotulo(level, f"item{n}{suffix}", (n, suffix), label, rest)
    return None


# Hierarchy inferred by a stack of allowed parents.
PARENTS: dict[NivelDispositivo, set[NivelDispositivo]] = {
    NivelDispositivo.PARAGRAFO: {NivelDispositivo.ARTIGO},
    NivelDispositivo.INCISO: {NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO},
    NivelDispositivo.ALINEA: {
        NivelDispositivo.ARTIGO,
        NivelDispositivo.PARAGRAFO,
        NivelDispositivo.INCISO,
    },
    NivelDispositivo.ITEM: {NivelDispositivo.INCISO, NivelDispositivo.ALINEA},
}
RANK = {
    NivelDispositivo.ARTIGO: 0,
    NivelDispositivo.PARAGRAFO: 1,
    NivelDispositivo.INCISO: 2,
    NivelDispositivo.ALINEA: 3,
    NivelDispositivo.ITEM: 4,
}

# "Il -", "Vl -", "VlIl -": "l" in place of "I" in the clause numeral (typo on the page).
ROMAN_WITH_L = re.compile(r"^([IVX]*l[IVXl]*)(?=\s*[-–—])")
# "Art. 359-M-A." (CP): double suffix, which RN-303 does not define (`art{n}{LETRA?}`).
DOUBLE_SUFFIX = re.compile(r"^Art(?:igo)?\.?\s*\d[\d.]*\s*[º°]?\s*-\s*[A-Z]{1,2}-[A-Z]{1,2}\b\.?")
# Line that looks like a label: if the adapter does not read it, a provision would be left out of
# the base.
LOOKS_LIKE_LABEL = re.compile(
    r"^(?:Art(?:igo)?s?\b|§|Paragrapho\b|Par[áa]grafo\s*\.|[IVXl]{2,7}\s+\S|[IVX]{1,7}\s+[a-zà-ú]"
    r"|[IVXLCl]{1,7}\s*[-–—]|[IVX](?:\s[IVX])+\s*[-–—]|\d+\s*[º°]\s)"
)

# --- Collective labels -----------------------------------------------------------------------

_GROUP_NUMBER = r"(\d{1,3}(?:\.\d{3})*)\s*(?:[º°o]\b|[º°])?(?:-([A-Z]{1,2})\b)?"
_GROUP = re.compile(
    r"^(Arts?\.|§§)\s*((?:" + _GROUP_NUMBER + r"\s*(?:,|e|a|ao|até)?\s*)+)(?=\s*(?:[(\-–—.:]|$))"
)


def collective_labels(text: str) -> list[Rotulo]:
    """Collective label ("§§ 4º e 5º (Revogados …)", "Arts. 10 a 12. (Revogados …)").

    Only for provisions without their own text (repealed or vetoed): each one gets the rest.
    """
    # "Art. 556. a Art. 560 (Revogado …)", "Art. 561. e Art. 562. (Revogado …)"
    text = re.sub(
        r"^Art\.?\s*(\d[\d.]*?)[º°o]?\.?\s*(a|e)\s+Art\.?\s*(\d[\d.]*?)[º°o]?\.?(?=\s|\()",
        r"Arts. \1 \2 \3",
        text,
    )
    m = _GROUP.match(text)
    if not m or not re.search(r"\d\D+\d", m.group(2)):
        return []
    rest = text[m.end() :].lstrip(" .:-–—")
    without, annotations = ler_anotacoes(rest.lstrip(" .:-–—"))
    marked = REPEALED_MARK.match(without) or VETOED_MARK.match(without)
    if not (
        marked or (not without and any(annotation_kind(a) == "revogacao" for a in annotations))
    ):
        return []
    level = NivelDispositivo.ARTIGO if m.group(1).startswith("Art") else NivelDispositivo.PARAGRAFO
    prefix = "art" if level is NivelDispositivo.ARTIGO else "par"
    items = [
        (int(x.group(1).replace(".", "")), (x.group(2) or ""))
        for x in re.finditer(_GROUP_NUMBER, m.group(2))
    ]
    span = re.search(r"\d\D*\b(?:a|ao|até)\b", m.group(2))
    if span and len(items) == 2 and not items[0][1] and not items[1][1]:
        items = [(i, "") for i in range(items[0][0], items[1][0] + 1)]
    elif span:
        return []
    label = text[: m.end()].strip()
    return [Rotulo(level, f"{prefix}{i}{suf}", (i, suf), label, rest) for i, suf in items]
