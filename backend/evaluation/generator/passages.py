"""Base index for the generator: the tree, the full text and the choice of a unique quoted text.

Uniqueness uses a normalization more aggressive than RN-404's (no accents and no punctuation at
all), over the full text in base order. Since deleting characters preserves the relation "is a
contiguous span of", a quoted text that appears only once here also appears only once under
RN-404, and the gold label does not depend on details of the validator's normalization.
"""

import random
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ipsis.base.aliases import ALIASES
from ipsis.base.files import read_amendment_blocks, read_provisions, read_statutes
from ipsis.domain import Provision, ProvisionStatus

_NON_ALNUM = re.compile(r"[^0-9a-zº°ª]+")
_WORD = re.compile(r"\S+")
_QUOTES = set("\"'“”‘’«»()")
_TRAILING_PUNCTUATION = ".,;:–—-"

# RN-201: citation cues. A quoted text with one of them would become another citation in the
# paragraph.
_CUES = {
    "art",
    "arts",
    "artigo",
    "artigos",
    "inciso",
    "incisos",
    "alinea",
    "alineas",
    "paragrafo",
    "paragrafos",
    "lei",
    "leis",
    "decreto",
    "codigo",
    "constituicao",
    "emenda",
    "caput",
}


def strong_normalize(text: str) -> str:
    """Aggressive normalization: no accents, lowercase, only letters and digits split by spaces."""
    unaccented = "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )
    return _NON_ALNUM.sub(" ", unaccented.casefold()).strip()


_STRONG_ALIASES = {strong_normalize(a) for a in ALIASES}


def light_normalize(text: str) -> str:
    """A milder normalization than RN-404's (NFC, lowercase, collapsed whitespace).

    A quoted text that matches this way also matches under RN-404, which only deletes and unifies
    more characters.
    """
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).casefold()).strip()


def article_number(id_: str) -> int:
    """The article number in the canonical ID (RN-303), without the letter suffix."""
    m = re.match(r"art(\d+)", id_.split(":", 1)[1])
    if m is None:
        raise ValueError(id_)
    return int(m[1])


def acceptable_quote(text: str) -> bool:
    """A quoted text without quotes, parentheses, digits or citation cues (RN-201)."""
    return not (_QUOTES & set(text) or any(c.isdigit() for c in text) or has_citation_cue(text))


def has_citation_cue(text: str) -> bool:
    """RN-201: a cue word, "§" or a statute name (RN-110)."""
    if "§" in text:
        return True
    strong = f" {strong_normalize(text)} "
    if _CUES & set(strong.split()):
        return True
    return any(f" {a} " in strong for a in _STRONG_ALIASES)


@dataclass
class GeneratorIndex:
    """The base's provisions, in preorder, with the normalized corpus for quoted-text search."""

    provisions: dict[str, Provision]
    children: dict[str | None, list[str]]
    statutes: list[str]
    repealed_statutes: set[str]
    corpus: str = ""
    spans: dict[str, tuple[int, int]] = field(default_factory=dict)
    blocks_start: int = 0  # in the corpus, the amendment blocks come after the provisions
    light_blocks: list[str] = field(default_factory=list)
    _traps: "Traps | None" = None

    @classmethod
    def load(cls, base_dir: Path) -> "GeneratorIndex":
        statutes = read_statutes(base_dir)
        provisions: list[Provision] = []
        block_texts: list[str] = []
        for s in statutes:
            provisions.extend(read_provisions(base_dir, s.id))
            block_texts.extend(b.text for b in read_amendment_blocks(base_dir, s.id))
        return cls.build(
            provisions,
            [s.id for s in statutes],
            {s.id for s in statutes if s.repealed},
            block_texts,
        )

    @classmethod
    def build(
        cls,
        provisions: list[Provision],
        statutes: list[str],
        repealed_statutes: set[str] | None = None,
        block_texts: list[str] | None = None,
    ) -> "GeneratorIndex":
        by_id = {p.id: p for p in provisions}
        children: dict[str | None, list[str]] = defaultdict(list)
        for p in sorted(provisions, key=lambda x: (x.statute_id, x.order)):
            children[p.parent_id].append(p.id)
        index = cls(by_id, dict(children), list(statutes), set(repealed_statutes or ()))
        index._build_corpus(block_texts or [])
        return index

    def _build_corpus(self, block_texts: list[str]) -> None:
        """Preorder by statute (RN-404: own text followed by the descendants, in order)."""
        parts: list[str] = []
        pos = 0

        def append(text: str, sep: str) -> int:
            nonlocal pos
            if parts:
                parts.append(sep)
                pos += len(sep)
            start = pos
            parts.append(text)
            pos += len(text)
            return start

        for statute in self.statutes:
            roots = [i for i in self.children.get(None, []) if i.split(":")[0] == statute]
            sep = "\n"  # a quoted text never crosses statutes
            stack = list(reversed(roots))
            while stack:
                id_ = stack.pop()
                strong = strong_normalize(self.provisions[id_].text)
                start = append(strong, sep)
                self.spans[id_] = (start, start + len(strong))
                sep = " "
                stack.extend(reversed(self.children.get(id_, [])))
        self.blocks_start = pos
        for text in block_texts:
            append(strong_normalize(text), "\n")
        self.corpus = "".join(parts)
        self.light_blocks = [light_normalize(t) for t in block_texts]

    # --- queries ---------------------------------------------------------------------------

    def ancestors(self, id_: str) -> list[str]:
        result = []
        parent = self.provisions[id_].parent_id
        while parent is not None:
            result.append(parent)
            parent = self.provisions[parent].parent_id
        return result

    def in_force_with_ancestors(self, id_: str) -> bool:
        """The provision and all its ancestors are in force."""
        return all(
            self.provisions[i].status is ProvisionStatus.IN_FORCE
            for i in [id_, *self.ancestors(id_)]
        )

    def descendants(self, id_: str) -> list[str]:
        result: list[str] = []
        stack = list(reversed(self.children.get(id_, [])))
        while stack:
            i = stack.pop()
            result.append(i)
            stack.extend(reversed(self.children.get(i, [])))
        return result

    def articles(self, statute: str) -> list[str]:
        return [i for i in self.children.get(None, []) if i.split(":")[0] == statute]

    def last_article_number(self, statute: str) -> int:
        return max(article_number(i) for i in self.articles(statute))

    def occurs(self, text: str) -> bool:
        """The text (already strongly normalized) appears somewhere in the base, blocks
        included."""
        return text in self.corpus

    def in_block_strong(self, strong: str) -> bool:
        """The quoted text (strongly normalized) appears in some amendment block."""
        return self.corpus.find(strong, self.blocks_start) >= 0

    def unique_among_provisions(self, strong: str, id_: str) -> bool:
        """Like `unique_in`, but ignoring the amendment blocks."""
        corpus = self.corpus[: self.blocks_start]
        first = corpus.find(strong)
        if first < 0 or corpus.find(strong, first + 1) >= 0:
            return False
        start, end = self.spans[id_]
        return start <= first and first + len(strong) <= end

    def full_text_strong(self, id_: str) -> str:
        """The provision's full text (RN-404), strongly normalized."""
        parts = [self.provisions[i].text for i in [id_, *self.descendants(id_)]]
        return strong_normalize(" ".join(parts))

    def related(self, a: str, b: str) -> bool:
        """One is an ancestor of the other (or they are the same)."""
        return a == b or a in self.ancestors(b) or b in self.ancestors(a)

    def traps(self, words: int) -> "Traps":
        """Quoted texts for the trap cases (computed once)."""
        if self._traps is None or self._traps.words != words:
            self._traps = _find_traps(self, words)
        return self._traps

    def unique_in(self, strong: str, id_: str) -> bool:
        """The quoted text appears only once in the base, inside the own text of `id_`."""
        first = self.corpus.find(strong)
        if first < 0 or self.corpus.find(strong, first + 1) >= 0:
            return False
        start, end = self.spans[id_]
        return start <= first and first + len(strong) <= end

    def unique_quote(
        self, id_: str, rng: random.Random, min_words: int, max_words: int
    ) -> str | None:
        """Picks a span of the provision's own text that appears only once in the base.

        The span has from `min_words` to `max_words` words, without quotes, parentheses or
        citation cues (RN-201), and without trailing punctuation.
        """
        text = self.provisions[id_].text
        words = list(_WORD.finditer(text))
        if len(words) < min_words:
            return None
        sizes = list(range(min_words, min(max_words, len(words)) + 1))
        rng.shuffle(sizes)
        for size in sizes[:3]:
            starts = list(range(len(words) - size + 1))
            rng.shuffle(starts)
            for i in starts:
                raw = text[words[i].start() : words[i + size - 1].end()]
                raw = raw.rstrip(_TRAILING_PUNCTUATION).rstrip()
                if not acceptable_quote(raw):
                    continue
                strong = strong_normalize(raw)
                if len(strong.split()) < min_words:
                    continue
                if self.unique_in(strong, id_):
                    return raw
        return None


@dataclass(frozen=True)
class Traps:
    """Quoted texts of `words` words, in a stable order.

    - `repeated`: (quoted text, provisions). Under the light normalization, the text is in the
      own text of two or more provisions in force with their ancestors (outside a repealed
      statute), with no ancestry relation between them, and in no amendment block (under the
      strong normalization). RN-406: there is no "exactly one" provision.
    - `in_blocks`: (quoted text, provision). The text is unique among the provisions (strong),
      is in the provision's own text and, under the light normalization, in an amendment
      block. RN-402 v1.4: the correction is blocked.
    """

    words: int
    repeated: list[tuple[str, tuple[str, ...]]]
    in_blocks: list[tuple[str, str]]


def _find_traps(ix: GeneratorIndex, words: int) -> Traps:
    by_quote: dict[str, dict[str, str]] = defaultdict(dict)  # light -> {id: raw quoted text}
    for id_, p in ix.provisions.items():
        # RN-406: only a provision in force with its ancestors and outside a repealed statute
        # (RN-102) counts; a copy of a text in CC/1916 or CPC/1973 does not make it ambiguous.
        if not ix.in_force_with_ancestors(id_) or id_.split(":")[0] in ix.repealed_statutes:
            continue
        ws = p.text.split()
        for k in range(len(ws) - words + 1):
            raw = " ".join(ws[k : k + words]).rstrip(_TRAILING_PUNCTUATION).rstrip()
            if len(raw.split()) != words or not acceptable_quote(raw):
                continue
            by_quote[light_normalize(raw)].setdefault(id_, raw)
    repeated: list[tuple[str, tuple[str, ...]]] = []
    in_blocks: list[tuple[str, str]] = []
    for light in sorted(by_quote):
        ids = sorted(by_quote[light])
        raw = by_quote[light][ids[0]]
        strong = strong_normalize(raw)
        if len(ids) >= 2:
            unrelated = all(not ix.related(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :])
            if unrelated and not ix.in_block_strong(strong):
                repeated.append((raw, tuple(ids)))
        elif any(light in b for b in ix.light_blocks) and ix.unique_among_provisions(
            strong, ids[0]
        ):
            in_blocks.append((raw, ids[0]))
    return Traps(words, repeated, in_blocks)
