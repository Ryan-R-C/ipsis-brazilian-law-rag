"""Citation extraction (RN-201 to RN-208).

Rules first (`extract_by_rule`); the LLM only on sentences with a citation hint that the rules
did not recognize (`extract_citations`). Stage 4 decisions that the RN do not fix:
- a paragraph is the text between line breaks (RN-204);
- items of a list or range get no quoted text, and quotes next to two citations in the same
  sentence have no owner (RN-206): this keeps the text of one provision from going to another;
- citations inside a quoted passage are not extracted (they are cross-references of the quoted
  text);
- "desta Lei", "do mesmo Código" and the like count as no statute, and inherit (RN-204);
- each item of a list or range carries the span of the whole citation.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

from ipsis.citations.normalization import read_provision
from ipsis.citations.numerals import legal_number, written_numbers
from ipsis.citations.provisions import (
    CHAIN_START,
    Chain,
    ChainUnit,
    Level,
    ProvisionReader,
    Value,
    read_suffix,
    suffix_end,
    write_path,
)
from ipsis.citations.statutes import Mention, StatuteReader
from ipsis.citations.text import fold, is_sentence_end, paragraphs, quoted_regions, sentences
from ipsis.config import load_config
from ipsis.domain import Citation, CitationType, ExtractionMethod
from ipsis.privacy import log_failure

log = logging.getLogger(__name__)

_STATUTE_LINK = re.compile(r"(?:\s*,)?\s*(?P<prep>d[oa]s?\s+)?")
_SINGULAR_LIST = re.compile(r"\s+(?:e|ou|a|ate)\s+\d")
_ANAPHORA = re.compile(
    r"(?:\s*,)?\s+(?:"
    r"d[oa]s?\s+(?:mesm|referid|citad|aludid|supracitad)[oa]s?\s+"
    r"(?:lei|codigo|diploma|constituicao|carta|consolidacao|estatuto|norma|texto)"
    r"|dest[ea]s?\s+(?:lei|codigo|diploma|constituicao|carta|consolidacao|estatuto|norma)"
    r"|d[oa]\s+(?:lei|codigo|diploma|norma)"
    r")(?![a-z])"
)
_LIST_JOINT = re.compile(r"\s*(?:,\s*(?:(?:e|ou)\s+)?|(?:e|ou)\s+)")
# A list joint that may carry an article before the next item ("art. 186 e o art. 187 do CC");
# the statute after the list is every item's (RN-203, user decision 2026-12-23).
_LIST_SHARE_JOINT = re.compile(r"\s*(?:,\s*(?:(?:e|ou)\s+)?|(?:e|ou)\s+)(?:(?:o|a|os|as)\s+)?")
_STATUTE_FIRST = re.compile(r"\s*,?\s*")
# Article without a label ("6º", "1.015 do", "6º-A"); not "6 meses" nor a year ("1988 da").
_LOOSE_ARTICLE_VALUE = re.compile(
    r"(?P<num>\d{1,3}(?:\.\d{3})*)(?:\s?[º°ª])?(?:[-–](?P<suf>[a-z](?:[-–][a-z])*))?"
    r"(?:(?<=[º°ª])|(?<=[-–][a-z])|(?=\s+d[oa]s?\s))(?![a-z0-9])"
)
# Mixed-list groups stay far from the indexes that step 3 uses as groups.
_MIXED_LIST_GROUP = 1_000_000
_WORD_START = re.compile(r"(?<![\w/])\w")
# RN-201: citation hints.
_HINT = re.compile(r"(?<![a-z0-9])(?:arts?|artigos?|incisos?|alineas?|leis?|decretos?)(?![a-z])|§")
_PLURAL_ARTICLES = re.compile(r"(?:arts\.?|artigos)(?![a-z])")

_Span = tuple[int, int]


@dataclass(slots=True)
class _Finding:
    """A chain of provisions and its statute, as found in the paragraph."""

    chain: Chain
    start: int  # of the span (includes the statute, when it comes before)
    end: int  # of the span (includes the statute or the anaphora, when they come after)
    statute: Mention | None = None
    anaphora: bool = False
    group: int = -1  # findings of the same list ("art. 186 e art. 187 do CC") share the group
    quotes: list[_Span] = field(default_factory=list)
    loose: bool = False  # unlabeled article in a list ("arts. 5º, § 2º e 6º"): written out in full


@dataclass(slots=True)
class _Unit:
    """Unit for RN-206: a group of specific citations or a generic reference."""

    start: int
    end: int
    simple: bool  # a single specific citation, which may receive quoted text
    findings: list[_Finding]


def _inside(p: int, spans: list[_Span]) -> bool:
    return any(a <= p < b for a, b in spans)


def extract_by_rule(text: str, *, max_range: int | None = None) -> list[Citation]:
    """RN-202 to RN-207: citations recognized by rule, in order of position."""
    if max_range is None:
        max_range = load_config().max_range
    folded = fold(text)
    citations: list[Citation] = []
    for start, end in paragraphs(text):
        citations.extend(_ParagraphExtractor(text, folded, start, end, max_range).extract())
    return citations


class _ParagraphExtractor:
    """RN-202 to RN-207 on one paragraph (RN-204: the text between line breaks).

    `extract` runs the steps in a fixed order; each step reads and updates `findings` and
    `loose_mentions`.
    """

    def __init__(self, text: str, folded: str, start: int, end: int, max_range: int) -> None:
        self.text = text
        self.folded = folded
        self.start = start
        self.end = end
        self.max_range = max_range
        self.quotes = quoted_regions(text, start, end)
        self.statutes = StatuteReader(folded, text)
        self.reader = ProvisionReader(folded, text, self._is_statute)
        self.findings: list[_Finding] = []
        self.loose_mentions: list[Mention] = []

    def extract(self) -> list[Citation]:
        """Steps 1 to 6, in this order: chains with the statute after them, statutes before a
        chain, statute shared by a list, inheritance (RN-204), quoted text (RN-206), citations."""
        self._find_chains()
        self._attach_statutes_before()
        self._share_list_statute()
        self._inherit_statute()
        return self._citations(self._quoted_text())

    def _quoted_text(self) -> list[_Unit]:
        """Step 5 (RN-206): group the findings into units and give each its quoted text."""
        units = _units(self.findings, self.loose_mentions)
        # Quotes a chain read as part of a provision ("art. 5º, I, “a”") are not quoted text.
        consumed = [(x.chain.start, x.chain.end) for x in self.findings]
        quotes = [q for q in self.quotes if not any(a <= q[0] and q[1] <= b for a, b in consumed)]
        _assign_quotes(self.text, units, quotes)
        return units

    def _is_statute(self, p: int, limit: int) -> bool:
        """Lets the provision reader tell a statute from a Roman numeral ("art. 6º, CDC")."""
        m = self.statutes.mention(p, limit, next_to_provision=True, accepts_roman=False)
        return m is not None

    # --- Step 1 -------------------------------------------------------------------------------

    def _find_chains(self) -> None:
        """Step 1 (RN-202): chains of provisions, with the statute that comes after them (or
        the anaphora)."""
        cursor = self.start
        for m in CHAIN_START.finditer(self.folded, self.start, self.end):
            p = m.start()
            if p < cursor or _inside(p, self.quotes):
                continue
            new_cursor = self._read_chain(p)
            if new_cursor is not None:
                cursor = new_cursor

    def _read_chain(self, p: int) -> int | None:
        """Step 1 at position `p`: records the finding(s) and returns where they end, or None
        when no chain starts there."""
        chain = self.reader.chain(p, self.end)
        if chain is None:
            return None
        chain, mention = self._chain_with_statute_after(p, chain)
        if mention is None:
            mixed_end = self._mixed_list(chain)
            if mixed_end is None:
                mixed_end = self._sibling_list(chain)
            if mixed_end is not None:
                return mixed_end
        finding = _Finding(chain, chain.start, chain.end)
        if mention is not None:
            finding.statute, finding.end = mention, mention.end
        elif anaphora := _ANAPHORA.match(self.folded, chain.end, self.end):
            finding.anaphora, finding.end = True, anaphora.end()
        self.findings.append(finding)
        return finding.end

    def _chain_with_statute_after(self, p: int, chain: Chain) -> tuple[Chain, Mention | None]:
        """Step 1 (RN-202, RN-203): the statute after the chain. "art. 186 e 187 do CC" (a list
        with the article in the singular) is read as a list only when the statute comes after."""
        mention = self._statute_after(chain)
        if mention is None and _SINGULAR_LIST.match(self.folded, chain.end, self.end):
            wide = self.reader.chain(p, self.end, singular_list=True)
            wide_mention = self._statute_after(wide) if wide else None
            if wide is not None and wide_mention is not None:
                return wide, wide_mention
        return chain, mention

    def _mixed_list(self, chain: Chain) -> int | None:
        """Step 1 (RN-203): "arts. 5º, § 2º e 6º da CF", where the 6º is another article of the
        list (stage 6). Records the findings and returns where they end, or None when it is not
        a mixed list. The group is created here, so that no item becomes a simple citation and
        takes the quotes (RN-206)."""
        loose = _loose_articles(self.folded, self.text, chain, self.end)
        mention = self._statute_after(loose[-1]) if loose else None
        if mention is None:
            return None
        group = _MIXED_LIST_GROUP + len(self.findings)
        self.findings.append(_Finding(chain, chain.start, chain.end, group=group))
        for s in loose[:-1]:
            self.findings.append(_Finding(s, s.start, s.end, group=group, loose=True))
        last = loose[-1]
        self.findings.append(
            _Finding(last, last.start, mention.end, mention, group=group, loose=True)
        )
        return mention.end

    def _sibling_list(self, chain: Chain) -> int | None:
        """Step 1 (RN-203, user decision 2026-12-23): "art. 5º, caput e § 1º, da CF", items of
        one article joined as a list and followed by the statute, which is every item's. Grouped
        like `_mixed_list`, so that no item takes the quotes (RN-206)."""
        items = self.reader.siblings(chain, _LIST_SHARE_JOINT, self.end)
        mention = self._statute_after(items[-1]) if items else None
        if mention is None:
            return None
        group = _MIXED_LIST_GROUP + len(self.findings)
        self.findings.append(_Finding(chain, chain.start, chain.end, group=group))
        for s in items[:-1]:
            self.findings.append(_Finding(s, s.start, s.end, group=group, loose=True))
        last = items[-1]
        self.findings.append(
            _Finding(last, last.start, mention.end, mention, group=group, loose=True)
        )
        return mention.end

    def _statute_after(self, chain: Chain) -> Mention | None:
        """Step 1 (RN-202): statute written right after the chain ("art. 186 do CC",
        "art. 5º, LXXVIII, da CF")."""
        link = _STATUTE_LINK.match(self.folded, chain.end, self.end)
        if link is None or link.end() == chain.end or _inside(link.end(), self.quotes):
            return None
        return self.statutes.mention(
            link.end(), self.end, next_to_provision=True, after_preposition=bool(link["prep"])
        )

    # --- Steps 2 to 4 -------------------------------------------------------------------------

    def _attach_statutes_before(self) -> None:
        """Step 2 (RN-202, RN-207): loose mentions. A statute right before a chain
        ("CF/88, art. 5º") goes to it; any other mention is a generic reference."""
        occupied = [(x.start, x.end) for x in self.findings]
        cursor = self.start
        for m in _WORD_START.finditer(self.folded, self.start, self.end):
            p = m.start()
            if p < cursor or _inside(p, self.quotes) or _inside(p, occupied):
                continue
            mention = self.statutes.mention(p, self.end, next_to_provision=False)
            if mention is None or any(a < mention.end and p < b for a, b in occupied):
                continue
            cursor = mention.end
            self._attach_statute_before(mention)

    def _attach_statute_before(self, mention: Mention) -> None:
        """Step 2 for one mention: the chain that starts right after it takes it as its statute,
        unless it already has one (or an anaphora)."""
        following = _STATUTE_FIRST.match(self.folded, mention.end, self.end)
        target = next((x for x in self.findings if following and x.start == following.end()), None)
        if target is not None and target.statute is None and not target.anaphora:
            target.statute, target.start = mention, mention.start
        else:
            self.loose_mentions.append(mention)

    def _share_list_statute(self) -> None:
        """Step 3 (RN-203): a list of chains that shares the final statute ("art. 186 e
        art. 187 do CC")."""
        for i in range(len(self.findings) - 1, 0, -1):
            a, b = self.findings[i - 1], self.findings[i]
            after_b = b.statute is not None and b.statute.start >= b.chain.end
            if a.statute is None and not a.anaphora and after_b:
                joint = _LIST_SHARE_JOINT.fullmatch(self.folded, a.chain.end, b.start)
                if joint:
                    b.group = b.group if b.group >= 0 else i
                    a.group = b.group
                    a.statute = b.statute

    def _inherit_statute(self) -> None:
        """Step 4 (RN-204): inheritance of the last statute cited in the paragraph."""
        mentions = sorted(
            [x.statute for x in self.findings if x.statute is not None] + self.loose_mentions,
            key=lambda m: m.end,
        )
        for x in self.findings:
            if x.statute is None:
                previous = [m for m in mentions if m.end <= x.start]
                if previous:
                    x.statute = previous[-1]

    # --- Step 6 -------------------------------------------------------------------------------

    def _citations(self, units: list[_Unit]) -> list[Citation]:
        """Step 6 (RN-203, RN-207): the citations, in order of position."""
        out: list[tuple[int, Citation]] = []
        for u in units:
            for x in u.findings:
                out.extend(_citations_of_finding(self.text, x, u, self.max_range))
            if not u.findings:
                out.append((u.start, _generic_citation(self.text, u)))
        return [c for _, c in sorted(out, key=lambda t: t[0])]


def _loose_articles(folded: str, text: str, chain: Chain, end: int) -> list[Chain]:
    """Loose numbers after a chain that starts with "arts." in the plural, with a single article
    read and a subdivision ("arts. 5º, § 2º e 6º"): each number is one more article of the list.
    The caller only accepts them if the statute comes right after the last one."""
    first = chain.units[0]
    if (
        first.level is not Level.ARTICLE
        or len(first.values) != 1
        or len(chain.units) < 2
        or not _PLURAL_ARTICLES.match(folded, first.start)
    ):
        return []
    loose: list[Chain] = []
    p = chain.end
    while (s := _LIST_JOINT.match(folded, p, end)) and s.end() > p:
        m = _LOOSE_ARTICLE_VALUE.match(folded, s.end(), end)
        if m is None:
            break
        q = suffix_end(m, text, end)  # RN-302 v1.6
        v = Value(
            text[m.start() : q],
            number=legal_number(m["num"]),
            suffix=read_suffix(m, text, q),
        )
        loose.append(Chain([ChainUnit(Level.ARTICLE, [v], m.start(), q)], m.start(), q))
        p = q
    return loose


def _units(findings: list[_Finding], loose_mentions: list[Mention]) -> list[_Unit]:
    """Step 5 (RN-206): groups the findings into units, in order of position."""
    units: list[_Unit] = []
    groups: dict[int, _Unit] = {}
    for x in findings:
        if x.group >= 0:
            u = groups.get(x.group)
            if u is None:
                u = groups[x.group] = _Unit(x.start, x.end, False, [])
                units.append(u)
            u.start, u.end = min(u.start, x.start), max(u.end, x.end)
            u.findings.append(x)
        else:
            units.append(_Unit(x.start, x.end, not x.chain.multiple, [x]))
    units += [_Unit(m.start, m.end, False, []) for m in loose_mentions]
    return sorted(units, key=lambda u: u.start)


def _assign_quotes(text: str, units: list[_Unit], quotes: list[_Span]) -> None:
    """Step 5 (RN-206): the quotes go to the citation immediately before or after them, in the
    same sentence, with no other citation nor other quotes in between; if both neighbors fit,
    to neither."""
    for a, b in quotes:
        before = [u for u in units if u.end <= a]
        after = [u for u in units if u.start >= b]
        candidates = []
        if before:
            u = before[-1]
            between = text[u.end : a]
            if not is_sentence_end(between) and not any(u.end <= x < a for x, _ in quotes):
                candidates.append(u)
        # Quotes that end with a full stop end the sentence: the citation after them is another's.
        ends_sentence = text[a + 1 : b - 1].rstrip()[-1:] in (".", "!", "?")
        if after and not ends_sentence:
            u = after[0]
            between = text[b : u.start]
            if not is_sentence_end(between) and not any(b <= x < u.start for x, _ in quotes):
                candidates.append(u)
        if len(candidates) == 1 and candidates[0].simple:
            candidates[0].findings[0].quotes.append((a, b))


def _generic_citation(text: str, u: _Unit) -> Citation:
    """Step 6 (RN-207): a statute mention without a provision."""
    return Citation(
        u.start,
        u.end,
        text[u.start : u.end],
        CitationType.GENERIC,
        text[u.start : u.end],
        None,
        None,
        ExtractionMethod.RULE,
    )


def _citations_of_finding(
    text: str, x: _Finding, u: _Unit, max_range: int
) -> list[tuple[int, Citation]]:
    """Step 6 (RN-203, RN-206): one specific citation per provision of the finding, each with the
    span of the whole unit; only a simple citation with one quoted passage gets quoted text."""
    start, end = u.start, u.end
    statute = text[x.statute.start : x.statute.end] if x.statute else None
    quoted_text = None
    position: tuple[int | None, int | None] = (None, None)
    if u.simple and len(x.quotes) == 1:
        a, b = x.quotes[0]
        quoted_text = text[a + 1 : b - 1]
        position = (a + 1, b - 1)
    paths = x.chain.paths(max_range)
    result = []
    for path in paths:
        if len(paths) == 1 and not x.chain.multiple and not x.loose:
            written = text[x.chain.start : x.chain.end]
        else:
            written = write_path(path)
        result.append(
            (
                start,
                Citation(
                    start,
                    end,
                    text[start:end],
                    CitationType.SPECIFIC,
                    statute,
                    written,
                    quoted_text,
                    ExtractionMethod.RULE,
                    *position,
                ),
            )
        )
    return result


# --- RN-201 and RN-208: extraction by LLM --------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LLMCitation:
    """A citation returned by the LLM: the exact span of the sentence and the parts as written."""

    span: str
    written_statute: str | None
    written_provision: str | None
    quoted_text: str | None


class LLMCitationExtractor(Protocol):
    """RN-201: extracts citations from a sentence. Implemented in `llm/` (stage 7); fake in
    tests."""

    def extract(self, span: str) -> Sequence[LLMCitation]: ...


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    citations: tuple[Citation, ...]
    llm_failures: int = 0  # RN-208: spans ignored because of a failure or an invalid format
    spans_without_llm: int = 0  # spans with a hint that were left without LLM (no extractor)


class _InvalidFormat(ValueError):
    pass


def extract_citations(
    text: str,
    *,
    llm_extractor: LLMCitationExtractor | None = None,
    max_range: int | None = None,
) -> ExtractionResult:
    """RN-201: rules first; the LLM only on sentences with a citation hint outside what the rules
    recognized. RN-208: a failure or an invalid format from the LLM ignores the sentence, without
    blocking the rest.
    """
    by_rule = extract_by_rule(text, max_range=max_range)
    specific = [(c.start, c.end) for c in by_rule if c.type is CitationType.SPECIFIC]
    covered = [(c.start, c.end) for c in by_rule]
    folded = fold(text)
    new: list[Citation] = []
    failures = without_llm = 0
    for par_start, par_end in paragraphs(text):
        quotes = quoted_regions(text, par_start, par_end)
        for a, b in sentences(text, par_start, par_end, quotes):
            if not _has_uncovered_hint(folded, a, b, covered, quotes):
                continue
            if llm_extractor is None:
                without_llm += 1
                continue
            try:
                new += _citations_from_llm(text, a, b, quotes, llm_extractor.extract(text[a:b]))
            except Exception as e:  # RN-208: any LLM failure only ignores the span
                failures += 1
                log_failure(log, "extração por LLM ignorada", e)  # RN-701
    new = [c for c in new if not any(c.start < y and x < c.end for x, y in specific)]
    # A generic citation inside a specific citation from the LLM gives way to it.
    kept = [
        c
        for c in by_rule
        if c.type is CitationType.SPECIFIC
        or not any(n.start <= c.start and c.end <= n.end for n in new)
    ]
    everything = sorted(kept + _inherit(text, kept, new), key=lambda c: c.start)
    return ExtractionResult(tuple(everything), failures, without_llm)


def _has_uncovered_hint(
    folded: str, a: int, b: int, covered: list[_Span], quotes: list[_Span]
) -> bool:
    """RN-201: the sentence has a citation hint outside the rules' citations and the quotes."""
    return any(
        not _inside(m.start(), covered) and not _inside(m.start(), quotes)
        for m in _HINT.finditer(folded, a, b)
    )


def _citations_from_llm(
    text: str, a: int, b: int, quotes: list[_Span], response: Sequence[LLMCitation]
) -> list[Citation]:
    """RN-208: an invalid format ignores the sentence. The span, the statute and the quoted text
    must be in the user's text as written: the LLM does not decide what was cited (RN-401)."""
    if not isinstance(response, list | tuple):
        raise _InvalidFormat("response is not a list")
    citations = []
    for item in response:
        if not isinstance(item, LLMCitation) or not item.span:
            raise _InvalidFormat("invalid item")
        p = text.find(item.span, a, b)
        if p < 0:
            raise _InvalidFormat("span outside the sentence")
        _check_llm_item(item)
        position = _quoted_text_position(text, a, b, quotes, item.quoted_text)
        citations.append(
            Citation(
                p,
                p + len(item.span),
                item.span,
                CitationType.SPECIFIC if item.written_provision else CitationType.GENERIC,
                item.written_statute,
                item.written_provision,
                item.quoted_text,
                ExtractionMethod.LLM,
                *position,
            )
        )
    return citations


def _check_llm_item(item: LLMCitation) -> None:
    """RN-208: the provision must be readable and written in the span, the citation must not be
    empty, and the statute must be in the span."""
    if item.written_provision is not None:
        read = read_provision(item.written_provision)
        if read is None or read[0] is None:
            raise _InvalidFormat("unreadable provision")
        if not _provision_in_span(read[0], item.span):
            raise _InvalidFormat("provision outside the span")
    if item.written_statute is None and item.written_provision is None:
        raise _InvalidFormat("empty citation")
    if item.written_statute is not None and item.written_statute not in item.span:
        raise _InvalidFormat("statute outside the span")


def _quoted_text_position(
    text: str, a: int, b: int, quotes: list[_Span], quoted_text: str | None
) -> tuple[int | None, int | None]:
    """RN-206: the LLM's quoted text must be exactly a quoted passage of the same sentence."""
    if quoted_text is None:
        return (None, None)
    matches = [
        (x + 1, y - 1)
        for x, y in quotes
        if a <= x and y <= b and text[x + 1 : y - 1] == quoted_text
    ]
    if not matches:
        raise _InvalidFormat("quoted text is not between quotes in the sentence")
    return matches[0]


_SEGMENT = re.compile(r"(art|par|inc|ali|item)(\d+|unico|[a-z])([A-Z]?)$")


def _provision_in_span(path: str, span: str) -> bool:
    """Guard of the LLM extraction (user decision, stage 7): every number of the provision that
    the LLM read must be written in the span (in digits, Roman numerals or words), as must the
    "único" of the sole paragraph, the letter of the subclause and the article suffix. Otherwise
    the LLM may have swapped the number, and the sentence is ignored (RN-208)."""
    folded = fold(span)
    numbers = written_numbers(span, folded)
    for seg in path.split("."):
        if seg == "cpt":
            continue
        m = _SEGMENT.match(seg)
        if m is None:
            return False
        level, value, suffix = m[1], m[2], m[3]
        if value == "unico":
            if "unico" not in folded:
                return False
        elif level == "ali":
            if not re.search(rf"\balinea\s+{value}\b|\b{value}\)", folded):
                return False
        elif int(value) not in numbers:
            return False
        if suffix and not re.search(rf"[\d.]+\D?\s*[-–]\s*{suffix.lower()}\b", folded):
            return False
    return True


def _inherit(text: str, by_rule: list[Citation], new: list[Citation]) -> list[Citation]:
    """RN-204 also for what came from the LLM: without a statute, it inherits the paragraph's
    last one."""
    pars = paragraphs(text)

    def paragraph(c: Citation) -> int:
        return next((i for i, (a, b) in enumerate(pars) if a <= c.start < b), -1)

    everything = sorted(by_rule + new, key=lambda c: c.start)
    result = []
    for c in new:
        if c.written_statute is None and c.written_provision is not None:
            previous = [
                d
                for d in everything
                if d.end <= c.start
                and d.written_statute is not None
                and paragraph(d) == paragraph(c)
            ]
            if previous:
                c = replace(c, written_statute=previous[-1].written_statute)
        result.append(c)
    return result
