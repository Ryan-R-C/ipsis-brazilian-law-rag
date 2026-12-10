"""Base index for the validator: tree, status along the line and search of the quoted text
(RN-404).

The text of each statute is concatenated in base order (pre-order), already normalized by
RN-404. The full text of a provision (its own followed by its descendants') is then a contiguous
span of that concatenation, and each occurrence of the quoted text leads to the deepest
provision whose full text contains it.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date

from ipsis.base.repository import BaseRepository, date_of_base
from ipsis.domain import AmendmentBlock, Provision, ProvisionLevel, ProvisionStatus, Statute
from ipsis.validator.comparison import normalize_piece, similarity

_ARTICLE = re.compile(r"art(\d+)([A-Z]?)$")
_WORD = re.compile(r"\w{4,}")
# RN-405: how many provisions, by words in common, get scored by similarity.
_PRESELECTION = 20


def _is_word_char(c: str) -> bool:
    return c.isalnum() or c == "_"


@dataclass(slots=True)
class _Corpus:
    """One statute's normalized text, with each provision's span in it."""

    text: str = ""
    starts: list[int] = field(default_factory=list)  # start of the own text, in pre-order
    ends: list[int] = field(default_factory=list)  # end of the full text
    ids: list[str] = field(default_factory=list)
    parents: list[int] = field(default_factory=list)  # index of the parent, or -1


class BaseIndex:
    """In-memory view of the base, built from a `BaseRepository` (no I/O of its own)."""

    def __init__(self, repo: BaseRepository) -> None:
        self.statutes: dict[str, Statute] = {d.id: d for d in repo.list_statutes()}
        self.provisions: dict[str, Provision] = {}
        self.children: dict[str, list[str]] = {}
        self.articles: dict[str, list[str]] = {}
        self._corpora: dict[str, _Corpus] = {}
        self._position: dict[str, tuple[str, int]] = {}
        for statute_id in sorted(self.statutes):
            self._index_statute(statute_id, repo.list_provisions(statute_id))
        self.blocks: list[AmendmentBlock] = repo.amendment_blocks()
        # RN-105 v1.7: ID in the base → position in the source (RN-402: out-of-base citation
        # and locks).
        self.nonstandard_structure: dict[str, str] = repo.nonstandard_structure()
        # Extraction orders the levels by RN-303 ("alínea a, inciso I" becomes `inc1.alia`), so
        # the position in the source is compared by its segments, without their order.
        self.source_positions: frozenset[tuple[str, ...]] = frozenset(
            unordered_segments(f) for f in self.nonstandard_structure.values()
        )
        self.structure_ancestors: frozenset[str] = frozenset(
            id_.rsplit(".", k)[0]
            for id_ in self.nonstandard_structure
            for k in range(1, id_.count(".") + 1)
        )
        self._normalized_blocks = [normalize_piece(b.text) for b in self.blocks]
        self.base_date: date | None = date_of_base(self.statutes.values())
        self._full_texts: dict[str, str] = {}
        self._by_word: dict[str, list[str]] | None = None

    def _index_statute(self, statute_id: str, provisions: list[Provision]) -> None:
        corpus = _Corpus()
        pieces: list[str] = []
        pos = 0
        for d in sorted(provisions, key=lambda d: d.order):
            self.provisions[d.id] = d
            self.children.setdefault(d.id, [])
            if d.parent_id is not None:
                self.children.setdefault(d.parent_id, []).append(d.id)
            if d.level is ProvisionLevel.ARTICLE:
                self.articles.setdefault(statute_id, []).append(d.id)
            piece = normalize_piece(d.text)
            if pieces:
                pos += 1  # separator
            self._position[d.id] = (statute_id, len(corpus.ids))
            corpus.starts.append(pos)
            corpus.ends.append(pos + len(piece))
            corpus.ids.append(d.id)
            corpus.parents.append(
                self._position[d.parent_id][1] if d.parent_id in self._position else -1
            )
            pieces.append(piece)
            pos += len(piece)
        for k in range(len(corpus.ids) - 1, -1, -1):  # full text ends where its last descendant's
            p = corpus.parents[k]
            if p >= 0:
                corpus.ends[p] = max(corpus.ends[p], corpus.ends[k])
        corpus.text = " ".join(pieces)
        self._corpora[statute_id] = corpus

    # --- Tree and status -----------------------------------------------------------------------

    def ancestors(self, provision_id: str) -> list[str]:
        """From the parent up to the root."""
        output = []
        parent = self.provisions[provision_id].parent_id
        while parent is not None:
            output.append(parent)
            parent = self.provisions[parent].parent_id
        return output

    def first_not_in_force(self, provision_id: str) -> Provision | None:
        """The provision itself or the nearest ancestor that is not VIGENTE."""
        for i in [provision_id, *self.ancestors(provision_id)]:
            if self.provisions[i].status is not ProvisionStatus.IN_FORCE:
                return self.provisions[i]
        return None

    def in_force_along_line(self, provision_id: str) -> bool:
        return self.first_not_in_force(provision_id) is None

    def descends_from(self, provision_id: str, ancestor_id: str) -> bool:
        return ancestor_id in self.ancestors(provision_id)

    def statute_repealed(self, provision_id: str) -> bool:
        return self.statutes[self.provisions[provision_id].statute_id].repealed

    # --- Text ----------------------------------------------------------------------------------

    def full_text(self, provision_id: str) -> str:
        """RN-404: own text followed by the descendants' text, in base order (not
        normalized)."""
        if provision_id not in self._full_texts:
            parts = [self.provisions[provision_id].text]
            parts += [self.full_text(f) for f in self.children.get(provision_id, [])]
            self._full_texts[provision_id] = " ".join(p for p in parts if p)
        return self._full_texts[provision_id]

    def in_one_text(self, provision_id: str, excerpt: str) -> bool:
        """The excerpt lies whole in the own text of a single provision of the subtree."""
        stack = [provision_id]
        while stack:
            i = stack.pop()
            if excerpt in self.provisions[i].text:
                return True
            stack.extend(self.children.get(i, []))
        return False

    def _deepest(self, corpus: _Corpus, start: int, end: int) -> str | None:
        """The deepest provision whose full text contains the span `start:end`."""
        k = bisect_right(corpus.starts, start) - 1
        while k >= 0 and end > corpus.ends[k]:
            k = corpus.parents[k]
        return corpus.ids[k] if k >= 0 else None

    def _occurrences(
        self, corpus: _Corpus, quoted: str, start: int = 0, end: int | None = None
    ) -> list[str]:
        """Occurrences on word boundaries: "dez" does not match inside "dezoito" (RN-404)."""
        text = corpus.text
        limit = len(text) if end is None else end
        found: list[str] = []
        p = text.find(quoted, start, limit)
        while p >= 0:
            q = p + len(quoted)
            whole_words = not (
                p > 0 and _is_word_char(text[p - 1]) and _is_word_char(quoted[0])
            ) and not (q < len(text) and _is_word_char(text[q]) and _is_word_char(quoted[-1]))
            d = self._deepest(corpus, p, q) if whole_words else None
            if d is not None and d not in found:
                found.append(d)
            p = text.find(quoted, p + 1, limit)
        return found

    def find(self, quoted: str) -> list[str]:
        """RN-404: for each occurrence of the quoted text (already normalized), the deepest
        provision whose full text contains it. No repeats, in statute and base order."""
        if not quoted:
            return []
        output: list[str] = []
        for statute_id in sorted(self._corpora):
            output += self._occurrences(self._corpora[statute_id], quoted)
        return output

    def find_in(self, provision_id: str, quoted: str) -> str | None:
        """RN-402, step 5a: the deepest provision, within the full text of `dispositivo_id`,
        where the quoted text appears (its first occurrence), or None."""
        if not quoted:
            return None
        statute_id, k = self._position[provision_id]
        corpus = self._corpora[statute_id]
        found = self._occurrences(corpus, quoted, corpus.starts[k], corpus.ends[k])
        return found[0] if found else None

    def blocks_with(self, quoted: str) -> list[AmendmentBlock]:
        """RN-402 v1.4: amendment blocks that the quoted text also matches."""
        if not quoted:
            return []
        return [
            b
            for b, t in zip(self.blocks, self._normalized_blocks, strict=True)
            if self._occurrences(_Corpus(t, [0], [len(t)], ["bloco"], [-1]), quoted)
        ]

    # --- Articles ------------------------------------------------------------------------------

    def neighbors(self, statute_id: str, path: str, count: int = 2) -> list[str]:
        """RN-405: neighboring articles (`quantos` before and after) of the cited article, from
        the nearest to the farthest, alternating before and after. The article itself is left
        out."""
        m = _ARTICLE.match(path.split(".", 1)[0])
        articles = self.articles.get(statute_id, [])
        if m is None or not articles:
            return []
        key = (int(m[1]), m[2])

        def key_of(id_: str) -> tuple[int, str]:
            a = _ARTICLE.match(id_.split(":", 1)[1])
            assert a is not None
            return int(a[1]), a[2]

        keys = [key_of(a) for a in articles]
        before = [a for a, k in zip(articles, keys, strict=True) if k < key][-count:][::-1]
        after = [a for a, k in zip(articles, keys, strict=True) if k > key][:count]
        output: list[str] = []
        for i in range(count):
            output += [side[i] for side in (before, after) if i < len(side)]
        return output

    # --- Similarity (RN-405) -------------------------------------------------------------------

    def similar(self, quoted: str, minimum: float) -> list[str]:
        """RN-405: provisions in force whose own text has similarity (section 12) ≥ `minimo`
        with the quoted text, from highest to lowest. Preselection by the words in common."""
        if self._by_word is None:
            self._by_word = {}
            for id_, d in self.provisions.items():
                if not self.in_force_along_line(id_):
                    continue
                for word in set(_WORD.findall(normalize_piece(d.text))):
                    self._by_word.setdefault(word, []).append(id_)
        shared_words: dict[str, int] = {}
        for word in set(_WORD.findall(quoted)):
            for id_ in self._by_word.get(word, ()):
                shared_words[id_] = shared_words.get(id_, 0) + 1
        order = {id_: i for i, id_ in enumerate(self.provisions)}
        pre = sorted(shared_words, key=lambda i: (-shared_words[i], order[i]))[:_PRESELECTION]
        scores = [(similarity(quoted, self.provisions[i].text).ratio, i) for i in pre]
        return [i for r, i in sorted(scores, key=lambda x: (-x[0], order[x[1]])) if r >= minimum]


def unordered_segments(provision_id: str) -> tuple[str, ...]:
    """RN-402 v1.7: key of the position in the source (the article and the other segments, in a
    fixed order)."""
    article, *rest = provision_id.split(".")
    return (article, *sorted(rest))
