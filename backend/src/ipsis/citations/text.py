"""Support for the extraction: folded text, paragraphs, quotes and sentences (RN-204, RN-206)."""

import re
import unicodedata

# The closing mark of each opening quote (RN-206: straight or curly).
_CLOSING = {"“": "”", "«": "»", '"': '"'}
# Abbreviations whose period does not end the sentence.
_ABBREVIATIONS = frozenset(
    {
        "art", "arts", "inc", "incs", "al", "als", "n", "no", "nos", "p", "pp", "pag", "pags",
        "fl", "fls", "ex", "dr", "dra", "sr", "sra", "min", "rel", "des", "v", "vs",
        "obs", "par", "num", "dec", "res",
    }
)  # fmt: skip
_SENTENCE_END = re.compile(r"(\w*)([.!?])(?=\s|$)")


def fold(text: str) -> str:
    """Lowercase and without accents, character by character: positions stay the original's."""
    out = []
    for c in text:
        base = unicodedata.normalize("NFD", c)[0]
        lowercase = base.lower()
        out.append(lowercase[0] if lowercase else c)
    return "".join(out)


def paragraphs(text: str) -> list[tuple[int, int]]:
    """RN-204: a paragraph is the span between line breaks (user decision, stage 4)."""
    result = []
    start = 0
    for m in re.finditer(r"\r\n|\r|\n", text):
        result.append((start, m.start()))
        start = m.end()
    result.append((start, len(text)))
    return [(a, b) for a, b in result if text[a:b].strip()]


def quoted_regions(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """RN-206: quoted passages in the paragraph, as (opening, after the closing)."""
    regions = []
    i = start
    while i < end:
        closing = _CLOSING.get(text[i])
        if closing is not None:
            j = text.find(closing, i + 1, end)
            if j > i + 1:
                regions.append((i, j + 1))
                i = j + 1
                continue
        i += 1
    return regions


def is_sentence_end(span: str) -> bool:
    """There is a sentence end in the span (an abbreviation's period does not count)."""
    for m in _SENTENCE_END.finditer(span):
        if m[2] != "." or fold(m[1]) not in _ABBREVIATIONS:
            return True
    return False


def sentences(
    text: str, start: int, end: int, quote_marks: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Sentences of the paragraph (without the spaces at the ends); punctuation inside quotes
    does not split."""
    result = []
    beginning = start
    for m in _SENTENCE_END.finditer(text, start, end):
        p = m.start(2)
        if any(a <= p < b for a, b in quote_marks):
            continue
        if m[2] == "." and fold(m[1]) in _ABBREVIATIONS:
            continue
        result.append((beginning, p + 1))
        beginning = p + 1
    result.append((beginning, end))
    clean = []
    for a, b in result:
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a < b:
            clean.append((a, b))
    return clean
