"""Comparison of the quoted text with the official text (RN-404) and T5 similarity (RN-402,
step 5c).

The comparison is by characters ("contiguous excerpt"), after the RN-404 normalization.
Provision labels appear only in the quoted text: in the base, the label is in
`Provision.label`, outside `text`.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

_QUOTES = re.compile(r"[“”„‟«»\"]")
_APOSTROPHES = re.compile(r"[‘’‚‛]")
_DASHES = re.compile(r"[‐‑‒–—―−]")
_SPACES = re.compile(r"\s+")
_FINAL_PUNCTUATION = ".,;:!?…"
# Source annotations in parentheses ("(Redação dada…)", "(Incluído…)", "(Revogado)", "(VETADO)").
_ANNOTATION = re.compile(
    r"\((?i:reda[çc][ãa]o\s+dada|inclu[íi]d[oa]|acrescid[oa]|revogad[oa]|vetad[oa]|renumerad[oa]"
    r"|suprimid[oa]|vide\b|vig[êe]ncia|regulamento|produ[çc][ãa]o\s+de\s+efeito)[^()]*\)"
)
_LABEL = (
    r"(?:(?i:art(?:igo)?\.?)\s*\d[\d.]*\s*[ºo°]?(?:\s*-\s*[A-Z])?\s*[.:–—-]?"
    r"|§\s*\d+\s*[ºo°]?(?:-[A-Z])?\s*[.:–—-]?"
    r"|(?i:par[áa]grafo\s+[úu]nico)\s*[.:–—-]?"
    r"|[IVXLCDM]+(?:-[A-Z])?\s*[–—-]"
    r"|[a-z]\))"
)
# A label at the start of the quoted text or after punctuation ("…; II – …").
_LABELS = re.compile(rf"(^|[;:.]\s+){_LABEL}\s*")
_TOKEN = re.compile(r"\w+")


def _without_annotations(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    return _ANNOTATION.sub(" ", t)


def _unify(text: str) -> str:
    t = text.lower()
    t = _QUOTES.sub('"', t)
    t = _APOSTROPHES.sub("'", t)
    t = _DASHES.sub("-", t)
    return _SPACES.sub(" ", t).strip()


def normalize_official(text: str) -> str:
    """RN-404: normalization of a text from the base (without the final punctuation)."""
    return _unify(_without_annotations(text)).rstrip(_FINAL_PUNCTUATION).strip()


def normalize_piece(text: str) -> str:
    """RN-404 for a piece of the full text: keeps the final punctuation, which separates the
    provision's text from the next child's text."""
    return _unify(_without_annotations(text))


def normalize_quoted(text: str) -> str:
    """RN-404: normalization of the quoted text, with the provision labels removed."""
    t = _without_annotations(text).strip()
    t = _QUOTES.sub('"', t).strip('"').strip()
    previous = None
    while previous != t:
        previous = t
        t = _LABELS.sub(lambda m: m[1], t)
    t = _unify(t)
    return t.strip("\"' ").rstrip(_FINAL_PUNCTUATION).strip().strip("\"' ").strip()


def count_words(normalized: str) -> int:
    """RN-404: words of the quoted text, already normalized."""
    return len(normalized.split())


@dataclass(frozen=True, slots=True)
class Similarity:
    """Best alignment of the quoted text with an excerpt of the official text."""

    ratio: float  # 0 to 1
    start: int = 0  # position of the aligned excerpt in the official text (NFC)
    end: int = 0


def similarity(quoted: str, official: str) -> Similarity:
    """RN-402, step 5c (metric recorded in section 12).

    The quoted text is aligned word by word, in order (Ratcliff/Obershelp, `difflib`), with the
    excerpt of the official text that aligns best with it; the excerpt runs from the first to
    the last matched word. Similarity = M / max(words of the quoted text, words of the excerpt),
    where M is the number of words in common: invented words and omitted words lower the score.
    Words are compared after the RN-404 normalization.
    """
    quoted_words = _TOKEN.findall(normalize_quoted(quoted))
    nfc_text = unicodedata.normalize("NFC", official)
    clean = _ANNOTATION.sub(lambda m: " " * len(m[0]), nfc_text).lower()
    tokens = list(_TOKEN.finditer(clean))
    official_words = [t[0] for t in tokens]
    if not quoted_words or not official_words:
        return Similarity(0.0)
    width = len(quoted_words) + 2
    positions: dict[str, list[int]] = {}
    for j, word in enumerate(quoted_words):
        positions.setdefault(word, []).append(j)
    starts = sorted(
        {
            min(max(i - j, 0), max(len(official_words) - width, 0))
            for i, word in enumerate(official_words)
            for j in positions.get(word, ())
        }
    )
    best = Similarity(0.0)
    for s in starts:
        window = official_words[s : s + width]
        blocks = [
            b
            for b in SequenceMatcher(
                None, quoted_words, window, autojunk=False
            ).get_matching_blocks()
            if b.size
        ]
        if not blocks:
            continue
        m = sum(b.size for b in blocks)
        first, last = s + blocks[0].b, s + blocks[-1].b + blocks[-1].size - 1
        ratio = m / max(len(quoted_words), last - first + 1)
        if ratio > best.ratio:
            best = Similarity(ratio, tokens[first].start(), tokens[last].end())
    return best
