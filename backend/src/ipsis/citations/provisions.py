"""Reading of the "provision" part of a citation (RN-202, RN-203, RN-302 to RN-305).

Reads the folded text (lowercase, without accents, same positions as the original) and looks at
the original only where case matters (a Roman numeral without the word "inciso"). Used by the
extraction, to find the citations, and by the normalization, to read `dispositivo_escrito`.
"""

import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum

from ipsis.citations.numerals import from_roman, legal_number, to_roman


class Level(IntEnum):
    """Depth of each level (RN-303). The caput takes the place of the paragraph."""

    ARTICLE = 0
    PARAGRAPH = 1
    CAPUT = 2  # same place as the paragraph; they never coexist
    CLAUSE = 3
    SUBCLAUSE = 4
    ITEM = 5


_DEPTH = {
    Level.ARTICLE: 0,
    Level.PARAGRAPH: 1,
    Level.CAPUT: 1,
    Level.CLAUSE: 2,
    Level.SUBCLAUSE: 3,
    Level.ITEM: 4,
}


@dataclass(frozen=True, slots=True)
class Value:
    """One written number (or letter) of a level."""

    raw: str
    number: int | None = None  # Arabic
    roman: str | None = None  # Roman letters, as written (may be invalid, RN-304)
    letter: str | None = None  # subclause
    suffix: str = ""  # added article/paragraph/clause ("-A"; chained: "M-A"), RN-302
    sole: bool = False  # sole paragraph


@dataclass(slots=True)
class ChainUnit:
    """One written level, with one or more values: a list whose items are single values or
    ranges ("I a III e V")."""

    level: Level
    values: list[Value]
    start: int
    end: int
    # Indices `i` where `values[i]` and `values[i + 1]` are the two ends of a range.
    ranges: list[int] = field(default_factory=list)


@dataclass(slots=True)
class Chain:
    """Written provision(s): units of distinct levels, with one article."""

    units: list[ChainUnit]
    start: int
    end: int

    @property
    def multiple(self) -> bool:
        return any(len(u.values) > 1 for u in self.units)

    def paths(self, max_range: int) -> list[list[tuple[Level, Value]]]:
        """RN-203: one path per provision (product of the expanded lists and ranges)."""
        ordered = sorted(self.units, key=lambda u: _DEPTH[u.level])
        options = [[(u.level, v) for v in _expand(u, max_range)] for u in ordered]
        return [list(c) for c in itertools.product(*options)]


# --- Expressions over the folded text ---------------------------------------------------------

_NUM = r"(?P<num>\d{1,3}(?:\.\d{3})+(?!\d)|\d+)(?P<ord>\s?[º°ª]|o(?![a-z0-9]))?"
# RN-302 v1.6: the chained suffix ("-M-A") is read whole, so that it is not cut.
_SUF = r"(?:[-–](?P<suf>[a-z](?:[-–][a-z])*)(?![a-z0-9]))?"
# Rest of a chained suffix that `_SUF` does not reach, read in the original text (RN-302 v1.6):
# "-AB", "-1", "–A", or with a space ("-M - A") when the next part is uppercase or a number.
_SUFFIX_REST = re.compile(r"(?:[-–][A-Za-z0-9]+|\s?[-–]\s?(?:[A-Z]+|\d+)(?![^\W\d_]))+")


def suffix_end(m: re.Match[str], original: str, limit: int) -> int:
    """RN-302 v1.6: where the value ends, counting the rest of a chained suffix."""
    if not m.groupdict().get("suf"):
        return m.end()
    r = _SUFFIX_REST.match(original, m.end(), limit)
    return r.end() if r else m.end()


def read_suffix(m: re.Match[str], original: str, end: int) -> str:
    """The suffix as in RN-303 ("A"); chained, with a hyphen ("M-A")."""
    if not m.groupdict().get("suf"):
        return ""
    raw = original[m.start("suf") : end]
    return re.sub(r"\s+", "", raw).replace("–", "-").upper()


_ROM = r"(?P<rom>[ivxlcdm]+)(?![a-z0-9])"
_VAL_ARTICLE = re.compile(_NUM + _SUF)
_VAL_PARAGRAPH = re.compile(rf"(?:{_NUM}|{_ROM}){_SUF}")
_VAL_CLAUSE = re.compile(rf"(?:{_ROM}|{_NUM}){_SUF}")
_VAL_SUBCLAUSE = re.compile(r"[\"“'‘]?(?P<letter>[a-z])[\"”'’]?(?![a-z0-9])")
_VAL_ITEM = re.compile(r"(?P<num>\d+)(?![\d.])")

_ART = r"(?P<pl>arts\.?|artigos)(?![a-z])\s*|(?:art\.?|artigo)(?![a-z])\s*"
_PAR = r"(?P<pl>§§|paragrafos(?![a-z]))\s*|(?:§|paragrafo(?![a-z])|par\.)\s*"
_INC = r"(?P<pl>incisos|incs\.)(?![a-z])\s*|(?:inciso(?![a-z])|inc\.)\s*"
_ALI = r"(?P<pl>alineas)(?![a-z])\s*|(?:alinea(?![a-z])|al\.)\s*"
_ITEM = r"(?P<pl>itens)(?![a-z])\s*|item(?![a-z])\s*"
_LABELS: tuple[tuple[Level, re.Pattern[str]], ...] = (
    (Level.ARTICLE, re.compile(_ART)),
    (Level.PARAGRAPH, re.compile(_PAR)),
    (Level.CLAUSE, re.compile(_INC)),
    (Level.SUBCLAUSE, re.compile(_ALI)),
    (Level.ITEM, re.compile(_ITEM)),
)
_SOLE = re.compile(r"(?:paragrafo|par\.|§)\s*unico(?![a-z])")
_CAPUT = re.compile(r"caput(?![a-z])")
_VALUE_BY_LEVEL = {
    Level.ARTICLE: _VAL_ARTICLE,
    Level.PARAGRAPH: _VAL_PARAGRAPH,
    Level.CLAUSE: _VAL_CLAUSE,
    Level.SUBCLAUSE: _VAL_SUBCLAUSE,
    Level.ITEM: _VAL_ITEM,
}
_LIST = re.compile(r"\s*,\s*(?:(?:e|ou)\s+)?|\s+(?:e|ou)\s+")
_RANGE = re.compile(r"\s+(?:a|ate)\s+")
_DESCENDS = re.compile(r"\s+d[oa]s?\s+")  # "inciso II do art. 1º"
_SUFFIX_SEPARATOR = re.compile(r"\s*,\s*|\s+")
_LOOSE_ROMAN = re.compile(_ROM + _SUF)
# The letter may be written in quotes ("a", “a”, 'a'): then it is the subclause, not quoted text.
_LOOSE_SUBCLAUSE = re.compile(
    r"(?P<open>[\"“'‘])?(?P<letter>[a-z])(?(open)[\"”'’])(?=\s*[,;:)]|\s*\.(?:\s|$)|\s*$)"
)

_QUOTE_PAIRS = {'"': '"', "“": "”", "'": "'", "‘": "’"}


def _paired(m: re.Match[str], original: str) -> bool:
    """A subclause letter in quotes needs the closing quote that matches the opening one."""
    if m["open"] is None:
        return True
    return original[m.end() - 1] == _QUOTE_PAIRS[original[m.start("open")]]


# Possible start of a chain (the first label).
CHAIN_START = re.compile(
    r"(?<![a-z0-9])(?:arts?(?![a-z])|artigos?(?![a-z])|§|paragrafos?(?![a-z])|par\.|incisos?(?![a-z])"
    r"|incs?\.|alineas?(?![a-z])|al\.|itens(?![a-z])|item(?![a-z])|caput(?![a-z]))"
)


def _value(m: re.Match[str], level: Level, original: str, end: int) -> Value:
    g = m.groupdict()
    raw = original[m.start() : end]
    suffix = read_suffix(m, original, end)
    if level is Level.SUBCLAUSE:
        return Value(raw, letter=g["letter"])
    if g.get("rom"):
        return Value(raw, roman=g["rom"].upper(), suffix=suffix)
    return Value(raw, number=legal_number(g["num"]), suffix=suffix)


def _expand(u: ChainUnit, max_range: int) -> list[Value]:
    """RN-203: each item of the list stays; each range in it is expanded (`_expand_range`)."""
    out: list[Value] = []
    i = 0
    while i < len(u.values):
        if i in u.ranges:
            out += _expand_range(u.level, u.values[i], u.values[i + 1], max_range)
            i += 2
        else:
            out.append(u.values[i])
            i += 1
    return out


def _expand_range(level: Level, a: Value, b: Value, max_range: int) -> list[Value]:
    """RN-203: a range with up to `max_range` provisions becomes all of them; above that,
    only the ends."""
    if a.suffix or b.suffix:
        return [a, b]
    if level is Level.SUBCLAUSE and a.letter and b.letter:
        begin, end = ord(a.letter), ord(b.letter)
        make: Callable[[int], Value] = lambda n: Value(chr(n), letter=chr(n))  # noqa: E731
    elif a.roman and b.roman:
        ra, rb = from_roman(a.roman), from_roman(b.roman)
        if ra is None or rb is None:
            return [a, b]
        begin, end = ra, rb
        make = lambda n: Value(to_roman(n), roman=to_roman(n))  # noqa: E731
    elif a.number is not None and b.number is not None:
        begin, end = a.number, b.number
        make = lambda n: Value(str(n), number=n)  # noqa: E731
    else:
        return [a, b]
    if end <= begin or end - begin + 1 > max_range:
        return [a, b]
    return [a, *(make(n) for n in range(begin + 1, end)), b]


class ProvisionReader:
    """Reads provision chains in `folded` (with `original` for the case), up to `limit`."""

    def __init__(
        self,
        folded: str,
        original: str,
        names_statute: Callable[[int, int], bool] | None = None,
    ) -> None:
        self.f = folded
        self.o = original
        # Whether a statute is mentioned at the position (to stop the suffix before it).
        self._names_statute = names_statute or (lambda _p, _lim: False)

    def _labeled_unit(
        self, p: int, limit: int, *, article: bool, singular_list: bool = False
    ) -> ChainUnit | None:
        m = _SOLE.match(self.f, p, limit)
        if m:
            return ChainUnit(Level.PARAGRAPH, [Value(self.o[p : m.end()], sole=True)], p, m.end())
        m = _CAPUT.match(self.f, p, limit)
        if m:
            return ChainUnit(Level.CAPUT, [Value("caput")], p, m.end())
        for level, label in _LABELS:
            if level is Level.ARTICLE and not article:
                continue
            r = label.match(self.f, p, limit)
            if r is None:
                continue
            plural = bool(r["pl"]) or (singular_list and level is Level.ARTICLE)
            u = self._values(level, r.end(), limit, plural=plural, start=p)
            if u is not None:
                return u
        return None

    def _values(
        self,
        level: Level,
        p: int,
        limit: int,
        *,
        plural: bool,
        start: int,
        loose_value: bool = False,
    ) -> ChainUnit | None:
        def read(q: int) -> re.Match[str] | None:
            m = (_LOOSE_ROMAN if loose_value else _VALUE_BY_LEVEL[level]).match(self.f, q, limit)
            if m is None:
                return None
            if loose_value and not self.o[m.start("rom") : m.end("rom")].isupper():
                return None  # a Roman numeral without the word "inciso" only in uppercase
            rom = m.groupdict().get("rom")
            capitalized = self.o[m.start("rom") : m.end("rom")].isupper() if rom else True
            if level is Level.PARAGRAPH and not capitalized:
                return None
            return m

        def value(m: re.Match[str]) -> Value:
            return _value(m, level, self.o, suffix_end(m, self.o, limit))

        def end_of(m: re.Match[str]) -> int:
            return suffix_end(m, self.o, limit)

        m = read(p)
        if m is None:
            return None
        values = [value(m)]
        end = end_of(m)
        ranges: list[int] = []
        while plural or loose_value:
            i = _RANGE.match(self.f, end, limit)
            m2 = read(i.end()) if i else None
            if loose_value and m2 is not None and self._names_statute(m2.start(), limit):
                m2 = None  # a statute name after "a" is not the end of a range
            if m2 is not None and (not ranges or ranges[-1] != len(values) - 2):
                ranges.append(len(values) - 1)  # RN-203: a range as an item of the list
                values.append(value(m2))
                end = end_of(m2)
                continue
            s = _LIST.match(self.f, end, limit)
            m2 = read(s.end()) if s else None
            if m2 is None or (loose_value and self._names_statute(m2.start(), limit)):
                break
            values.append(value(m2))
            end = end_of(m2)
        return ChainUnit(level, values, start, end, ranges)

    def siblings(self, chain: Chain, joint: re.Pattern[str], limit: int) -> list[Chain]:
        """RN-203 (user decision, 2026-12-23): more items of the same article after the chain,
        joined as a list ("art. 5º, caput e § 1º", "art. 5º, inciso I, e o inciso II"). Each
        item keeps the levels of the chain above its own and becomes a chain of its own."""
        if chain.units[0].level is not Level.ARTICLE or len(chain.units) < 2:
            return []
        items: list[Chain] = []
        deepest = _DEPTH[chain.units[-1].level]
        p = chain.end
        while (s := joint.match(self.f, p, limit)) and s.end() > p:
            u = self._labeled_unit(s.end(), limit, article=False)
            if u is None:
                break
            if _DEPTH[u.level] > deepest or (
                items and _DEPTH[u.level] > _DEPTH[items[-1].units[-1].level]
            ):
                return []  # a deeper item: whose level it hangs from is not written
            above = [x for x in chain.units if _DEPTH[x.level] < _DEPTH[u.level]]
            items.append(Chain([*above, u], u.start, u.end))
            p = u.end
        return items

    def chain(self, p: int, limit: int, *, singular_list: bool = False) -> Chain | None:
        """RN-202: lower levels before the article ("inciso II do art. 1º"), the article and the
        levels after it ("art. 5º, LXXVIII", "art. 927, parágrafo único")."""
        units: list[ChainUnit] = []
        while True:
            u = self._labeled_unit(p, limit, article=True, singular_list=singular_list)
            if u is None:
                return None
            units.append(u)
            p = u.end
            if u.level is Level.ARTICLE:
                break
            d = _DESCENDS.match(self.f, p, limit)
            if d is None:
                return None
            p = d.end()
        end = p
        while True:
            s = _SUFFIX_SEPARATOR.match(self.f, end, limit)
            if s is None:
                break
            q = s.end()
            comma = "," in s[0]
            if self._names_statute(q, limit):
                break
            u = self._labeled_unit(q, limit, article=False)
            if u is None and comma:
                u = self._values(Level.CLAUSE, q, limit, plural=False, start=q, loose_value=True)
                if u is None and units[-1].level is Level.CLAUSE:
                    a = _LOOSE_SUBCLAUSE.match(self.f, q, limit)
                    if a and self.o[a.start("letter")].islower() and _paired(a, self.o):
                        u = ChainUnit(
                            Level.SUBCLAUSE, [Value(a["letter"], letter=a["letter"])], q, a.end()
                        )
            if u is None:
                break
            units.append(u)
            end = u.end
        depths = [_DEPTH[u.level] for u in units]
        if len(set(depths)) != len(depths):
            return None
        return Chain(units, units[0].start, end)


@dataclass(slots=True)
class Segments:
    """Path of the canonical ID (RN-303), with the alternative reading of RN-305."""

    path: str | None
    alternative: str | None = None
    impossible_hierarchy: bool = False
    invalid_roman: bool = False
    parts: list[str] = field(default_factory=list)
    chained_suffix: bool = False  # RN-302 v1.6: no canonical ID


def segments(path: list[tuple[Level, Value]]) -> Segments:
    """RN-302 to RN-305: from the written path to the canonical ID, without the statute."""
    parts: list[str] = []
    alternatives: list[str] = []
    impossible = False
    invalid = False
    deep = max(_DEPTH[n] for n, _ in path)
    if any("-" in v.suffix for _, v in path):
        return Segments(None, chained_suffix=True)  # RN-302 v1.6
    for level, v in path:
        if level is Level.CAPUT:
            if _DEPTH[level] == deep:  # RN-303: cpt only when it is the deepest
                parts.append("cpt")
                alternatives.append("cpt")
            continue
        if level is Level.ARTICLE:
            seg = alt = f"art{v.number}{v.suffix}"
        elif level is Level.PARAGRAPH:
            if v.sole:
                seg = alt = "parunico"
            elif v.roman is not None:  # RN-305: paragraph with a Roman numeral
                n = from_roman(v.roman)
                invalid |= n is None
                impossible = True
                seg, alt = f"par{n}{v.suffix}", f"inc{n}{v.suffix}"
            else:
                seg = alt = f"par{v.number}{v.suffix}"
        elif level is Level.CLAUSE:
            if v.roman is not None:
                n = from_roman(v.roman)
                invalid |= n is None  # RN-304
                seg = alt = f"inc{n}{v.suffix}"
            else:  # RN-305: clause with an Arabic number
                impossible = True
                seg, alt = f"inc{v.number}{v.suffix}", f"par{v.number}{v.suffix}"
        elif level is Level.SUBCLAUSE:
            seg = alt = f"ali{v.letter}"
        else:
            seg = alt = f"item{v.number}"
        parts.append(seg)
        alternatives.append(alt)
    if invalid:
        return Segments(None, invalid_roman=True)
    return Segments(
        ".".join(parts),
        ".".join(alternatives) if impossible else None,
        impossible_hierarchy=impossible,
        parts=parts,
    )


def write_path(path: list[tuple[Level, Value]]) -> str:
    """Descending form of an expanded item of a list or range ("inciso II do art. 5º")."""
    names = {
        Level.ARTICLE: "art. {}",
        Level.PARAGRAPH: "§ {}",
        Level.CLAUSE: "inciso {}",
        Level.SUBCLAUSE: "alínea {}",
        Level.ITEM: "item {}",
    }
    parts = []
    for level, v in sorted(path, key=lambda x: -_DEPTH[x[0]]):
        if level is Level.CAPUT:
            parts.append("caput")
        elif v.sole:
            parts.append("parágrafo único")
        else:
            raw = v.letter or v.roman or str(v.number)
            if level is not Level.SUBCLAUSE and v.number is not None:
                raw = f"{v.number}"
            parts.append(names[level].format(raw + (f"-{v.suffix}" if v.suffix else "")))
    return " do ".join(parts)
