"""Statute mentions in the text (RN-202, RN-207) and statute resolution (RN-110, RN-205, RN-301).

Three forms of mention:
- an alias from the closed dictionary (RN-110), compared ignoring case and accents;
- a norm by type + number (+ year): "Lei 8.078/90", "DL 5.452/43", "Lei Complementar nº 95/98";
- a statute outside the dictionary: a norm name with a capital letter ("Decreto nº 9.580/2018",
  "Estatuto do Idoso") or, next to a provision, an acronym ("LINDB"). It is not resolved (RN-402,
  step 1d).
"""

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from ipsis.base.aliases import ALIASES, normalize_name, resolve_alias, statute_expressions
from ipsis.base.rn_statutes import statutes_by_number
from ipsis.citations.numerals import full_year
from ipsis.citations.text import fold
from ipsis.domain import StatuteType


class MentionType(StrEnum):
    """How the statute is written. The values are internal."""

    ALIAS = "APELIDO"
    NUMBER = "NUMERO"
    UNKNOWN = "DESCONHECIDO"


@dataclass(frozen=True, slots=True)
class Mention:
    inicio: int
    fim: int
    tipo: MentionType


# --- Norm by number (over the folded text) -------------------------------------------------------

_MONTHS = "janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_NORM = re.compile(
    r"(?<![a-z0-9])(?P<tipo>lei\s+complementar|lc|decreto[\s-]+lei|del|dl|lei)\.?\s*"
    r"(?:n(?:[º°o]|\.\s*[º°o]?|ro\.?|umero)?\s*\.?\s*)?"
    r"(?P<num>\d{1,3}(?:\.\d{3})+|\d+)(?![\d.]\d)"
    r"(?:\s*/\s*(?P<aa>\d{4}|\d{2})(?!\d)"
    rf"|,?\s+de\s+(?:\d{{1,2}}\s?[º°o]?\s+de\s+(?:{_MONTHS})\s+de\s+)?(?P<ano>\d{{4}})(?!\d))?"
)
_NORM_TYPES = {
    "lei": StatuteType.LAW,
    "lc": StatuteType.COMPLEMENTARY_LAW,
    "del": StatuteType.DECREE_LAW,
    "dl": StatuteType.DECREE_LAW,
}


def _norm_type(written: str) -> StatuteType:
    t = re.sub(r"[\s-]+", " ", written)
    if t == "lei complementar":
        return StatuteType.COMPLEMENTARY_LAW
    if t == "decreto lei":
        return StatuteType.DECREE_LAW
    return _NORM_TYPES[t]


# --- Aliases (RN-110) -----------------------------------------------------------------------------

_ALIAS = re.compile(
    r"(?<![a-z0-9/])(?:"
    + "|".join(re.escape(a).replace(r"\ ", r"\s+") for a in sorted(ALIASES, key=len, reverse=True))
    + r")(?![a-z0-9])"
)
# Acronym aliases in RN-110 ("CF", "CPC/15", "NCPC"): they only count written in capitals.
_ACRONYMS = frozenset(
    normalize_name(e)
    for d in set(ALIASES.values())
    for e in statute_expressions(d)
    if e == e.upper()
)
# An alias with a year or number the dictionary lacks ("CF/1988", "CPC de 1939"): outside it.
_EXTENSION = re.compile(r"\s*/\s*\d{2,4}(?!\d)|\s+de\s+\d{4}(?!\d)")
# A qualifier after the name that makes it another statute ("Código Civil antigo", "Constituição
# paulista", "Código Penal militar"): outside the dictionary (RN-110; RN-402, step 1d).
_QUALIFIERS = (
    r"antig[oa]s?|anterior(?:es)?|revogad[oa]s?|velh[oa]s?|estadua(?:l|is)|municipa(?:l|is)"
    r"|distrita(?:l|is)|militar(?:es)?|estrangeir[oa]s?|brasileir[oa]s?|comentad[oa]s?"
    r"|frances[a]?|portugues[a]?|alema[o]?|italian[oa]|argentin[oa]|espanhol[a]?|ingles[a]?"
    r"|american[oa]|chilen[oa]|uruguai[oa]|japones[a]?|suic[oa]"
    r"|paulista|carioca|mineir[oa]|baian[oa]|gauch[oa]|pernambucan[oa]|goian[oa]|capixaba"
    r"|potiguar|paraiban[oa]|alagoan[oa]|sergipan[oa]|acrean[oa]|[a-z-]+ense"
)
_QUALIFIER = re.compile(rf"\s+(?:{_QUALIFIERS})(?![a-z])")

# --- Norm name outside the dictionary -------------------------------------------------------------

_KEYWORD = re.compile(
    r"(?:lei\s+complementar|decreto[\s-]+lei|decreto|lei|medida\s+provisoria|emenda\s+constitucional"
    r"|resolucao|portaria|instrucao\s+normativa|estatuto|codigo|consolidacao|constituicao"
    r"|regimento|regulamento|convencao|tratado)(?![a-z])"
)
_NUMBER = r"(?:\d{1,3}(?:\.\d{3})+(?!\d)|\d+)"
_CAPITALIZED_PROVISION = r"(?:Art|Arts|Artigo|Artigos|Inciso|Incisos|Parágrafo|Alínea|Caput)\b"
# Over the original text (case matters in names).
_CONTINUATION = re.compile(
    rf"\s+n(?:º|°|o|\.)\s*º?\s*{_NUMBER}(?:\s*/\s*\d{{2,4}}(?!\d))?"
    rf"|\s+{_NUMBER}(?:\s*/\s*\d{{2,4}}(?!\d))?"
    rf"|,?\s+de\s+\d{{1,2}}\s?º?\s+de\s+(?:{_MONTHS.replace('marco', 'mar[cç]o')})\s+de\s+\d{{4}}"
    r"|,?\s+de\s+\d{4}(?!\d)"
    r"|(?:\s+(?:de|da|do|das|dos|e|à|às|ao|aos|para|sobre))*\s+"
    rf"(?!{_CAPITALIZED_PROVISION})[A-ZÀ-Ý][\wÀ-ÿ]*(?:-[\wÀ-ÿ]+)?"
)
_CAPITALIZED_NAME = re.compile(rf"(?!{_CAPITALIZED_PROVISION})[A-ZÀ-Ý][\wÀ-ÿ]*(?:-[\wÀ-ÿ]+)?")
# Lowercase complement of "lei"/"código" next to a provision ("da lei de licitações").
_COMPLEMENT = re.compile(r"(?:\s+(?:de|da|do|das|dos|sobre))+\s+[\wÀ-ÿ]+")
_ACRONYM = re.compile(r"[A-Z][A-Z0-9]{1,9}(?:/\d{2,4})?(?![\wÀ-ÿ])")
_ONLY_ROMAN = re.compile(r"[IVXLCDM]+")


class StatuteReader:
    """Finds statute mentions at a position of the text."""

    def __init__(self, folded: str, original: str) -> None:
        self.f = folded
        self.o = original

    def _continue(self, end: int, limit: int, *, complement: bool = False) -> int:
        while True:
            c = _CONTINUATION.match(self.o, end, limit) or _QUALIFIER.match(self.f, end, limit)
            if c is None and complement:
                c = _COMPLEMENT.match(self.o, end, limit)
            if c is None:
                return end
            end = c.end()

    def mention(
        self,
        p: int,
        limit: int,
        *,
        next_to_provision: bool,
        accepts_roman: bool = True,
        after_preposition: bool = False,
    ) -> Mention | None:
        """The longest mention that starts at `p`.

        - An acronym alias ("CF", "CPC/15") only in capitals: "cf." (confira) is not the CF.
        - A spelled-out alias on its own (without a provision) needs some capital letter:
          lowercase "constituição" alone is not a mention (stage 4 decision). Next to a provision,
          any case.
        - An alias followed by a year or qualifier the dictionary lacks stays outside it.
        - After "do/da" next to a provision, a capitalized name or "lei"/"código" with a
          complement ("da lei municipal nº 1.234/2010") is a statute outside the dictionary
          (step 1d).
        """
        if p >= limit:
            return None  # nothing left: a reference at the end of the text has no statute after it
        if p > 0 and (self.f[p - 1].isalnum() or self.f[p - 1] == "/"):
            return None
        candidates: list[Mention] = []
        m = _NORM.match(self.f, p, limit)
        if m:
            candidates.append(Mention(p, m.end(), MentionType.NUMBER))
        m = _ALIAS.match(self.f, p, limit)
        if m:
            written = self.o[p : m.end()]
            acronym = normalize_name(written) in _ACRONYMS
            if (
                all(not c.isalpha() or c.isupper() for c in written)
                if acronym
                else next_to_provision or any(c.isupper() for c in written)
            ):
                e = _EXTENSION.match(self.f, m.end(), limit) or _QUALIFIER.match(
                    self.f, m.end(), limit
                )
                if e:
                    end = self._continue(e.end(), limit)
                    candidates.append(Mention(p, end, MentionType.UNKNOWN))
                else:
                    candidates.append(Mention(p, m.end(), MentionType.ALIAS))
        free_name = next_to_provision and after_preposition
        if self.o[p].isupper() or free_name:
            m = _KEYWORD.match(self.f, p, limit)
            if m:
                end = self._continue(m.end(), limit, complement=free_name)
                if end > m.end():
                    candidates.append(Mention(p, end, MentionType.UNKNOWN))
        if free_name:
            m = _CAPITALIZED_NAME.match(self.o, p, limit)
            if m:
                candidates.append(Mention(p, self._continue(m.end(), limit), MentionType.UNKNOWN))
        if next_to_provision and self.o[p].isupper():
            s = _ACRONYM.match(self.o, p, limit)
            if s and (accepts_roman or not _ONLY_ROMAN.fullmatch(s[0])):
                candidates.append(Mention(p, s.end(), MentionType.UNKNOWN))
        if not candidates:
            return None
        # The longest; on a tie, the order above (number, alias, name, acronym).
        return max(candidates, key=lambda c: c.fim)


# --- Resolution (RN-301) --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WrittenNorm:
    """A norm identified by type + number (+ year), as written (RN-301; RN-402, step 1)."""

    tipo: StatuteType
    numero: int
    ano: int | None


@dataclass(frozen=True, slots=True)
class ResolvedStatute:
    diploma_id: str | None = None
    norma: WrittenNorm | None = None
    apelido_desconhecido: bool = False
    diplomas_possiveis: tuple[str, ...] = ()


def resolve_statute(written: str | None, today: date) -> ResolvedStatute:
    """RN-301: by the dictionary (RN-110) or by type + number + year.

    Without a year, it resolves only when type and number match exactly one statute of
    RN-101/102 (stage 4 decision); otherwise the norm stays, with the possible statutes (RN-402,
    step 1e).
    """
    if written is None:
        return ResolvedStatute()
    f = fold(written.strip())
    m = _NORM.fullmatch(f)
    if m:
        written_year = m["aa"] or m["ano"]
        norm = WrittenNorm(
            _norm_type(m["tipo"]),
            int(m["num"].replace(".", "")),
            full_year(written_year, today) if written_year else None,
        )
        ids = statutes_by_number(norm.tipo, norm.numero, norm.ano)
        if len(ids) == 1:
            return ResolvedStatute(diploma_id=ids[0])
        return ResolvedStatute(norma=norm, diplomas_possiveis=tuple(ids))
    statute_id = resolve_alias(written)
    if statute_id is not None:
        return ResolvedStatute(diploma_id=statute_id)
    return ResolvedStatute(apelido_desconhecido=True)
