"""Source annotations: status and last amendment (RN-106 and RN-107).

The page writes them in parentheses after the text ("(Redação dada pela Lei nº …)",
"(Vide …)"). They are split from the text, classified by verb and dated.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

_AMENDMENT_VERBS = (
    r"Reda[çc][ãa]o\s+dada|Reda[çc][ãa]o(?=\s+pel)|Inclu[íi]d[oa]|Acrescid[oa]|Acrescentad[oa]|Restabelecid[oa]"
    r"|Express[ãa]o\s+substitu[íi]da"
)
_REPEAL_VERBS = r"Revogad[oa]s?|Suprimid[oa]s?|Eliminad[oa]s?"
# Rectification: RN-107 says the rectified norm (here, the statute itself) prevails, a case it
# does not define; on a provision, it becomes an error.
_RECTIFICATION_VERBS = r"Corrigid[oa]|Retificad[oa]"
# "Redação restabelecida pelo …": the page does not say which norm gave the restored wording
# (RN-107); it only counts with a rule in the closed table `RESTORATIONS` (see
# `ProvisionBuilder._restoration`).
_RESTORATION_VERBS = r"Reda[çc][ãa]o\s+restabelecida|Reda[çc][ãa]o\s+restaurada"
_NEUTRAL_VERBS = (
    r"Vide|Vig[êe]ncia|Regulamento|Regulamenta[çc][ãa]o|Renumerad[oa]|Produ[çc][ãa]o\s+de"
    r"|Promulga[çc][ãa]o|Execu[çc][ãa]o|Efic[áa]cia|Revigorad[oa]|Mantid[oa]"
)
_ANNOTATION = re.compile(
    # "(Capítulo acrescentado pela …)", "(Inciso X renumerado pela …)": the name comes first.
    r"\(\s*(?:(?:Cap[íi]tulo|Se[çc][ãa]o|Subse[çc][ãa]o|T[íi]tulo|Livro|Parte|Inciso|Al[íi]nea"
    r"|Artigo|Par[áa]grafo|Item)(?:\s+[\w.º°-]+)?\s+)?(?P<verbo>"
    + "|".join(
        (
            _RESTORATION_VERBS,
            _AMENDMENT_VERBS,
            _REPEAL_VERBS,
            _RECTIFICATION_VERBS,
            _NEUTRAL_VERBS,
        )
    )
    + r")\b(?P<resto>[^()]*(?:\([^()]*\)[^()]*)*)\)",
    re.IGNORECASE,
)
# Parenthesis naming a norm that `_ANNOTATION` did not read: an unrecognized annotation.
SUSPECT_ANNOTATION = re.compile(
    r"\([^()]*\bpel[oa]s?\s+(?:Lei|Decreto|Medida|Emenda|Constitui)[^()]*\)", re.IGNORECASE
)
VETOED_MARK = re.compile(r"^\(?\s*vetad[oa]s?\s*\)?\s*[.;,”\"]*$", re.IGNORECASE)
# Repeal mark: in parentheses, or the word alone / followed by the norm. "Revogado o
# livramento, …" (CP, art. 88) is statute text, not a mark.
REPEALED_MARK = re.compile(
    r"^(?:\(\s*(?:revogad|suprimid|eliminad)[oa]s?\b"
    r"|(?:revogad|suprimid|eliminad)[oa]s?\b\s*(?:pel[oa]s?\b|[.;,]*$))",
    re.IGNORECASE,
)
# "(Revogado)", "(VETADO)": status mark without a norm; it stays in the text, as in the tree.
_BARE_MARK = re.compile(r"^\(\s*(?:revogad|vetad|suprimid|eliminad)[oa]s?\s*\)$", re.IGNORECASE)
MONTHS = {
    m: i
    for i, m in enumerate(
        (
            "janeiro",
            "fevereiro",
            "março",
            "abril",
            "maio",
            "junho",
            "julho",
            "agosto",
            "setembro",
            "outubro",
            "novembro",
            "dezembro",
        ),
        1,
    )
}
# "de 21.3.1995"; "de 1º.10.1973" (ordinal on the first day of the month); ", 11.10.1945"
# (without "de", only with a four-digit year).
_DOTTED_DATE = re.compile(
    r"(?:\bde\s+(\d{1,2})[º°o]?\s*\.\s*(\d{1,2})\s*\.\s*(\d{2,4})"
    r"|,\s*(\d{1,2})[º°o]?\.(\d{1,2})\.(\d{4}))\b"
)
_LONG_DATE = re.compile(r"\bde\s+(\d{1,2})[º°o]?\s+de\s+([a-zç]+)\s+de\s+(\d{4})\b", re.I)
_YEAR = re.compile(r"\bde\s+(\d{4})\b")


@dataclass(frozen=True, slots=True)
class Annotation:
    verb: str
    norm: str  # what comes after "pela"/"pelo", without the date
    text: str  # the whole annotation, as in the source
    norm_date: date | None
    year: int | None


def _four_digit_year(year: str) -> int:
    n = int(year)
    return n if n >= 100 else (1900 + n if n > 30 else 2000 + n)


def _annotation_date(text: str) -> tuple[date | None, int | None]:
    m = _DOTTED_DATE.search(text)
    if m:
        day, month, year = (m.group(1), m.group(2), m.group(3)) if m.group(1) else m.group(4, 5, 6)
        try:
            d = date(_four_digit_year(year), int(month), int(day))
        except ValueError:
            return None, None
        return d, d.year
    m = _LONG_DATE.search(text)
    if m and m.group(2).lower() in MONTHS:
        d = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        return d, d.year
    m = _YEAR.search(text)
    return None, (int(m.group(1)) if m else None)


def read_annotations(text: str) -> tuple[str, list[Annotation]]:
    """Splits the source annotations ("(Redação dada pela Lei nº …)", "(Vide …)") from the
    text."""
    annotations = []
    for m in _ANNOTATION.finditer(text):
        raw = re.sub(r"\s+", " ", m.group(0)).strip()
        if _BARE_MARK.match(raw):
            continue
        rest = m.group("resto")
        n = re.search(r"\bpel[oa]s?\s+(.+)$", rest, re.IGNORECASE | re.S)
        # Without "pela" ("Redação dada Decreto-lei nº …"): the norm is what follows the verb.
        norm = n.group(1).strip() if n else rest.strip()
        norm = re.sub(r",?\s+de\s+(?:\d.*|\d{4}).*$", "", norm).strip() if norm else ""
        norm_date, year = _annotation_date(rest)
        annotations.append(Annotation(m.group("verbo"), norm, raw, norm_date, year))
    without = re.sub(
        r"\s+",
        " ",
        _ANNOTATION.sub(lambda m: m.group(0) if _BARE_MARK.match(m.group(0)) else " ", text),
    ).strip()
    # Annotation without the closing parenthesis at the end of the line (source error).
    unclosed = _ANNOTATION.search(without + ")")
    if unclosed and unclosed.end() == len(without) + 1 and without.rfind("(") == unclosed.start():
        without_unclosed, extra = read_annotations(without + ")")
        return without_unclosed, annotations + extra
    return without, annotations


def annotation_kind(a: Annotation) -> str:
    """Kind of the annotation: "alteracao", "revogacao", "retificacao", "restauracao" or
    "neutra"."""
    if re.match(_AMENDMENT_VERBS, a.verb, re.I):
        return "alteracao"
    if re.match(r"Renumerad", a.verb, re.I) and re.search(r"nova\s+reda", a.text, re.I):
        # RN-107: renumbering is not an amendment, but "com nova redação" is.
        return "alteracao"
    if re.match(_REPEAL_VERBS, a.verb, re.I):
        return "revogacao"
    if re.match(_RECTIFICATION_VERBS, a.verb, re.I):
        return "retificacao"
    if re.match(_RESTORATION_VERBS, a.verb, re.I):
        return "restauracao"
    return "neutra"


def norm_with_date(a: Annotation) -> str:
    """Name of the norm as in the source, with the date (e.g. "Lei nº 9.008, de 21.3.1995")."""
    m = re.search(r"\bpel[oa]s?\s+(.+?)\s*\)?$", a.text, re.IGNORECASE)
    if m:
        return m.group(1).rstrip(")").strip()
    m = re.search(r"^\(\s*" + re.escape(a.verb) + r"\s+(.+?)\s*\)?$", a.text, re.IGNORECASE)
    return m.group(1).rstrip(")").strip() if m else a.norm


# RN-107: date from LexML when the source only has the year. Takes (type in the URN, number,
# year).
LexmlDates = Callable[[str, str, int], "date | None"]
# Only the simple form "Tipo nº N, de AAAA" (with the irregular spellings of the source:
# "Leinº", "Lei 12.550. de"): an annotation with more than one norm is not looked up.
_NORM_WITH_YEAR_ONLY = re.compile(
    r"^(?:pel[oa]s?\s+)?"
    r"(?P<tipo>Lei\s+Complementar|Lcp|Lei|Decreto[-\s]?lei|Medida\s+provis[óo]ria)"
    r"\s*(?:n[º°o]\.?)?\s*(?P<num>\d{1,3}(?:\.?\d{3})*(?:-\d+)?)\s*[,.]?\s+de\s+(?P<ano>\d{4})\.?$",
    re.IGNORECASE,
)
_URN_TYPE = {
    "lei complementar": "lei.complementar",
    "lcp": "lei.complementar",
    "lei": "lei",
    "decreto-lei": "decreto.lei",
    "decreto lei": "decreto.lei",
    "decretolei": "decreto.lei",
    "medida provisória": "medida.provisoria",
    "medida provisoria": "medida.provisoria",
}


def norm_for_lexml(norm: str) -> tuple[str, str, int] | None:
    """(type in the URN, number, year) of the amending norm written with the year only, or
    None."""
    m = _NORM_WITH_YEAR_ONLY.match(norm)
    if m is None:
        return None
    urn_type = _URN_TYPE.get(re.sub(r"\s+", " ", m["tipo"]).casefold())
    return (urn_type, m["num"].replace(".", ""), int(m["ano"])) if urn_type else None
