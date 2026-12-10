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
from ipsis.validator.comparison import normalizar_peca, similaridade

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


class IndiceBase:
    """In-memory view of the base, built from a `RepositorioBase` (no I/O of its own)."""

    def __init__(self, repo: BaseRepository) -> None:
        self.diplomas: dict[str, Statute] = {d.id: d for d in repo.list_statutes()}
        self.dispositivos: dict[str, Provision] = {}
        self.filhos: dict[str, list[str]] = {}
        self.artigos: dict[str, list[str]] = {}
        self._corpora: dict[str, _Corpus] = {}
        self._position: dict[str, tuple[str, int]] = {}
        for statute_id in sorted(self.diplomas):
            self._index_statute(statute_id, repo.list_provisions(statute_id))
        self.blocos: list[AmendmentBlock] = repo.amendment_blocks()
        # RN-105 v1.7: ID in the base → position in the source (RN-402: out-of-base citation
        # and locks).
        self.estrutura_fora_do_padrao: dict[str, str] = repo.nonstandard_structure()
        # Extraction orders the levels by RN-303 ("alínea a, inciso I" becomes `inc1.alia`), so
        # the position in the source is compared by its segments, without their order.
        self.posicoes_na_fonte: frozenset[tuple[str, ...]] = frozenset(
            segmentos_sem_ordem(f) for f in self.estrutura_fora_do_padrao.values()
        )
        self.ancestrais_de_estrutura: frozenset[str] = frozenset(
            id_.rsplit(".", k)[0]
            for id_ in self.estrutura_fora_do_padrao
            for k in range(1, id_.count(".") + 1)
        )
        self._normalized_blocks = [normalizar_peca(b.text) for b in self.blocos]
        self.data_base: date | None = date_of_base(self.diplomas.values())
        self._full_texts: dict[str, str] = {}
        self._by_word: dict[str, list[str]] | None = None

    def _index_statute(self, statute_id: str, provisions: list[Provision]) -> None:
        corpus = _Corpus()
        pieces: list[str] = []
        pos = 0
        for d in sorted(provisions, key=lambda d: d.order):
            self.dispositivos[d.id] = d
            self.filhos.setdefault(d.id, [])
            if d.parent_id is not None:
                self.filhos.setdefault(d.parent_id, []).append(d.id)
            if d.level is ProvisionLevel.ARTICLE:
                self.artigos.setdefault(statute_id, []).append(d.id)
            piece = normalizar_peca(d.text)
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

    def ascendentes(self, dispositivo_id: str) -> list[str]:
        """From the parent up to the root."""
        output = []
        parent = self.dispositivos[dispositivo_id].parent_id
        while parent is not None:
            output.append(parent)
            parent = self.dispositivos[parent].parent_id
        return output

    def primeiro_nao_vigente(self, dispositivo_id: str) -> Provision | None:
        """The provision itself or the nearest ancestor that is not VIGENTE."""
        for i in [dispositivo_id, *self.ascendentes(dispositivo_id)]:
            if self.dispositivos[i].status is not ProvisionStatus.IN_FORCE:
                return self.dispositivos[i]
        return None

    def vigente_na_linha(self, dispositivo_id: str) -> bool:
        return self.primeiro_nao_vigente(dispositivo_id) is None

    def descende_de(self, dispositivo_id: str, ascendente_id: str) -> bool:
        return ascendente_id in self.ascendentes(dispositivo_id)

    def diploma_revogado(self, dispositivo_id: str) -> bool:
        return self.diplomas[self.dispositivos[dispositivo_id].statute_id].repealed

    # --- Text ----------------------------------------------------------------------------------

    def texto_integral(self, dispositivo_id: str) -> str:
        """RN-404: own text followed by the descendants' text, in base order (not
        normalized)."""
        if dispositivo_id not in self._full_texts:
            parts = [self.dispositivos[dispositivo_id].text]
            parts += [self.texto_integral(f) for f in self.filhos.get(dispositivo_id, [])]
            self._full_texts[dispositivo_id] = " ".join(p for p in parts if p)
        return self._full_texts[dispositivo_id]

    def em_um_texto(self, dispositivo_id: str, trecho: str) -> bool:
        """The excerpt lies whole in the own text of a single provision of the subtree."""
        stack = [dispositivo_id]
        while stack:
            i = stack.pop()
            if trecho in self.dispositivos[i].text:
                return True
            stack.extend(self.filhos.get(i, []))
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

    def achar(self, citado: str) -> list[str]:
        """RN-404: for each occurrence of the quoted text (already normalized), the deepest
        provision whose full text contains it. No repeats, in statute and base order."""
        if not citado:
            return []
        output: list[str] = []
        for statute_id in sorted(self._corpora):
            output += self._occurrences(self._corpora[statute_id], citado)
        return output

    def achar_em(self, dispositivo_id: str, citado: str) -> str | None:
        """RN-402, step 5a: the deepest provision, within the full text of `dispositivo_id`,
        where the quoted text appears (its first occurrence), or None."""
        if not citado:
            return None
        statute_id, k = self._position[dispositivo_id]
        corpus = self._corpora[statute_id]
        found = self._occurrences(corpus, citado, corpus.starts[k], corpus.ends[k])
        return found[0] if found else None

    def blocos_com(self, citado: str) -> list[AmendmentBlock]:
        """RN-402 v1.4: amendment blocks that the quoted text also matches."""
        if not citado:
            return []
        return [
            b
            for b, t in zip(self.blocos, self._normalized_blocks, strict=True)
            if self._occurrences(_Corpus(t, [0], [len(t)], ["bloco"], [-1]), citado)
        ]

    # --- Articles ------------------------------------------------------------------------------

    def vizinhos(self, diploma_id: str, caminho: str, quantos: int = 2) -> list[str]:
        """RN-405: neighboring articles (`quantos` before and after) of the cited article, from
        the nearest to the farthest, alternating before and after. The article itself is left
        out."""
        m = _ARTICLE.match(caminho.split(".", 1)[0])
        articles = self.artigos.get(diploma_id, [])
        if m is None or not articles:
            return []
        key = (int(m[1]), m[2])

        def key_of(id_: str) -> tuple[int, str]:
            a = _ARTICLE.match(id_.split(":", 1)[1])
            assert a is not None
            return int(a[1]), a[2]

        keys = [key_of(a) for a in articles]
        before = [a for a, k in zip(articles, keys, strict=True) if k < key][-quantos:][::-1]
        after = [a for a, k in zip(articles, keys, strict=True) if k > key][:quantos]
        output: list[str] = []
        for i in range(quantos):
            output += [side[i] for side in (before, after) if i < len(side)]
        return output

    # --- Similarity (RN-405) -------------------------------------------------------------------

    def parecidos(self, citado: str, minimo: float) -> list[str]:
        """RN-405: provisions in force whose own text has similarity (section 12) ≥ `minimo`
        with the quoted text, from highest to lowest. Preselection by the words in common."""
        if self._by_word is None:
            self._by_word = {}
            for id_, d in self.dispositivos.items():
                if not self.vigente_na_linha(id_):
                    continue
                for word in set(_WORD.findall(normalizar_peca(d.text))):
                    self._by_word.setdefault(word, []).append(id_)
        shared_words: dict[str, int] = {}
        for word in set(_WORD.findall(citado)):
            for id_ in self._by_word.get(word, ()):
                shared_words[id_] = shared_words.get(id_, 0) + 1
        order = {id_: i for i, id_ in enumerate(self.dispositivos)}
        pre = sorted(shared_words, key=lambda i: (-shared_words[i], order[i]))[:_PRESELECTION]
        scores = [(similaridade(citado, self.dispositivos[i].text).razao, i) for i in pre]
        return [i for r, i in sorted(scores, key=lambda x: (-x[0], order[x[1]])) if r >= minimo]


def segmentos_sem_ordem(dispositivo_id: str) -> tuple[str, ...]:
    """RN-402 v1.7: key of the position in the source (the article and the other segments, in a
    fixed order)."""
    article, *rest = dispositivo_id.split(".")
    return (article, *sorted(rest))
