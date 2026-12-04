"""Reading the Planalto page: strict cp1252 decoding and splitting into lines.

The page is read as a sequence of lines (a break at <p>, <br>, <div>, table cells…), each one
in pieces marked as struck through or not. The tree is never built: see `_Tokenizer`.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser

CODIFICACAO = "cp1252"

# Tags that end a line.
_BREAKS = {
    "p",
    "br",
    "div",
    "td",
    "th",
    "tr",
    "table",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "center",
    "blockquote",
}
_STRIKE = {"strike", "s", "del"}
_VOID = {"br", "img", "meta", "link", "hr", "input", "col", "area", "base", "wbr"}
_IGNORED = {"script", "style", "title", "head"}


@dataclass(frozen=True, slots=True)
class Linha:
    """A line of the page, in pieces marked as struck through or not."""

    trechos: tuple[tuple[str, bool], ...]

    @staticmethod
    def _join(parts: Iterator[str]) -> str:
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    @property
    def vivo(self) -> str:
        return self._join(t for t, struck in self.trechos if not struck)

    @property
    def riscado(self) -> str:
        return self._join(t for t, struck in self.trechos if struck)

    @property
    def completo(self) -> str:
        return self._join(t for t, _ in self.trechos)


class _Tokenizer(HTMLParser):
    """Splits the page into lines without relying on the HTML tree.

    The Planalto pages have broken markup (e.g. `</html>` in the middle of the text); a tree
    parser drops what comes after it. Only line breaks and strike-through matter here.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[Linha] = []
        self._stack: list[tuple[str, bool]] = []
        self._current: list[tuple[str, bool]] = []
        self._ignoring = 0

    def break_line(self) -> None:
        if self._current:
            self.lines.append(Linha(tuple(self._current)))
            self._current = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORED:
            self._ignoring += 1
            return
        if tag in _BREAKS:
            self.break_line()
        if tag in _VOID:
            return
        style = (dict(attrs).get("style") or "").lower().replace(" ", "")
        self._stack.append((tag, tag in _STRIKE or "line-through" in style))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BREAKS:
            self.break_line()

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORED:
            self._ignoring = max(0, self._ignoring - 1)
            return
        if tag in _BREAKS:
            self.break_line()
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._ignoring:
            return
        self._current.append((data, any(struck for _, struck in self._stack)))


def decodificar(conteudo: bytes) -> str:
    """The page declares no charset; Planalto uses windows-1252. An invalid byte is an error."""
    return conteudo.decode(CODIFICACAO, errors="strict")


def linhas_da_pagina(texto_html: str) -> list[Linha]:
    tokenizer = _Tokenizer()
    tokenizer.feed(texto_html)
    tokenizer.close()
    tokenizer.break_line()
    return [line for line in tokenizer.lines if line.completo]


def limpar(texto: str) -> str:
    """Normalized spaces; no space before punctuation (it comes from the page layout)."""
    t = re.sub(r"\s+", " ", texto).strip()
    t = re.sub(r"\s+([,.;:)])", r"\1", t)
    return re.sub(r"([(])\s+", r"\1", t)
