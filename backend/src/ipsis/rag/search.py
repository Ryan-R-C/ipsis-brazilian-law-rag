"""RAG search over the base (TEC-3: the unit is the whole article, with its descendants).

Lexical search (BM25) and semantic search (local embeddings) combined by reciprocal rank fusion
(RRF). Deterministic: same base, same query, same order; ties broken by the ID. It also serves as
the validator's `BuscaAfirmacao` (RN-405), where it only orders candidates.
"""

import hashlib
import logging
import math
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from ipsis.citations.texto import dobrar
from ipsis.domain import StatusDispositivo
from ipsis.validator.indice import IndiceBase

log = logging.getLogger(__name__)

_WORD = re.compile(r"\w{2,}")
_K1, _B = 1.5, 0.75  # BM25
_RRF = 60  # reciprocal rank fusion (Cormack et al., 2009)
SEARCH_CANDIDATES = 5  # RN-405: the validator cuts at MAX_CANDIDATOS


class Embedder(Protocol):
    """Local embeddings. Each row is the vector of one text."""

    name: str

    def embed(self, texts: list[str]) -> NDArray[np.floating]: ...


def article_text(index: IndiceBase, article_id: str) -> str:
    """The article with its descendants, one line per provision ("label text"), in the base's
    order. Official text, with nothing added."""
    lines = []
    stack = [article_id]
    while stack:
        current = stack.pop()
        d = index.dispositivos[current]
        lines.append(f"{d.rotulo} {d.texto}".strip())
        stack.extend(reversed(index.filhos.get(current, [])))
    return "\n".join(lines)


def _words(text: str) -> list[str]:
    return _WORD.findall(dobrar(text))


def _normalize(m: NDArray[np.floating]) -> NDArray[np.float32]:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    out: NDArray[np.float32] = m / norms
    return out


class HybridSearch:
    def __init__(
        self,
        index: IndiceBase,
        embedder: Embedder | None = None,
        *,
        cache_dir: Path | None = None,
    ) -> None:
        self.index = index
        self.embedder = embedder
        # Only articles in force of statutes in force: the RAG must not cite what no longer holds.
        self.ids = [
            a
            for statute_id in sorted(index.artigos)
            if not index.diplomas[statute_id].revogado
            for a in index.artigos[statute_id]
            if index.dispositivos[a].status is StatusDispositivo.VIGENTE
        ]
        self.texts = [article_text(index, a) for a in self.ids]
        self._statute = np.array([index.dispositivos[a].diploma_id for a in self.ids])
        self._bm25_index()
        self._vectors = self._embeddings(cache_dir) if embedder is not None else None

    # --- BM25 -------------------------------------------------------------------------------

    def _bm25_index(self) -> None:
        self._freqs = [Counter(_words(t)) for t in self.texts]
        self._lengths = np.array([sum(f.values()) for f in self._freqs], dtype=np.float64)
        self._mean = float(self._lengths.mean()) if len(self._lengths) else 0.0
        self._postings: dict[str, list[tuple[int, int]]] = {}
        for i, f in enumerate(self._freqs):
            for word, n in f.items():
                self._postings.setdefault(word, []).append((i, n))
        total = len(self.ids)
        self._idf = {
            w: math.log(1 + (total - len(docs) + 0.5) / (len(docs) + 0.5))
            for w, docs in self._postings.items()
        }

    def _bm25(self, query: str) -> NDArray[np.float64]:
        scores = np.zeros(len(self.ids))
        for word in set(_words(query)):
            idf = self._idf.get(word)
            if idf is None:
                continue
            for i, n in self._postings[word]:
                norm = 1 - _B + _B * self._lengths[i] / self._mean
                scores[i] += idf * n * (_K1 + 1) / (n + _K1 * norm)
        return scores

    # --- Embeddings ---------------------------------------------------------------------------

    def _embeddings(self, cache_dir: Path | None) -> NDArray[np.float32]:
        assert self.embedder is not None
        path = None
        if cache_dir is not None:
            h = hashlib.sha256(self.embedder.name.encode())
            for i, t in zip(self.ids, self.texts, strict=True):
                h.update(f"\0{i}\0{t}".encode())
            path = cache_dir / f"embeddings-{h.hexdigest()[:16]}.npy"
            if path.exists():
                return np.load(path)  # type: ignore[no-any-return]
        log.info("calculando embeddings de %d artigos", len(self.ids))
        vectors = _normalize(self.embedder.embed(self.texts))
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, vectors)
        return vectors

    # --- Query --------------------------------------------------------------------------------

    def _rank(self, scores: NDArray[np.float64], valid: NDArray[np.bool_]) -> list[int]:
        idx = [int(i) for i in np.flatnonzero(valid & (scores > 0))]
        return sorted(idx, key=lambda i: (-scores[i], self.ids[i]))

    def retrieve(self, query: str, k: int, statute_id: str | None = None) -> list[str]:
        """The `k` articles closest to the query (RRF of the lexical and semantic searches)."""
        valid = (
            np.ones(len(self.ids), dtype=bool)
            if statute_id is None
            else self._statute == statute_id
        )
        rankings: list[list[int]] = [self._rank(self._bm25(query), valid)]
        if self.embedder is not None and self._vectors is not None:
            q = _normalize(self.embedder.embed([query]))[0]
            cos = self._vectors @ q
            idx = [int(i) for i in np.flatnonzero(valid)]
            rankings.append(sorted(idx, key=lambda i: (-float(cos[i]), self.ids[i])))
        fused: dict[int, float] = {}
        for ranking in rankings:
            for rank, i in enumerate(ranking):
                fused[i] = fused.get(i, 0.0) + 1.0 / (_RRF + rank + 1)
        order = sorted(fused, key=lambda i: (-fused[i], self.ids[i]))
        return [self.ids[i] for i in order[:k]]

    def buscar(self, frase: str, diploma_id: str) -> list[str]:
        """RN-405 (`BuscaAfirmacao.buscar`; the name follows the protocol in `validator`): the
        claim's sentence, in the same statute."""
        return self.retrieve(frase, SEARCH_CANDIDATES, diploma_id)

    def texts_of(self, ids: Iterable[str]) -> list[tuple[str, str]]:
        return [(i, article_text(self.index, i)) for i in ids]


class FastembedEmbedder:
    """Local embeddings with fastembed (ONNX). The model is downloaded once to `cache_dir`."""

    def __init__(self, model: str, cache_dir: Path) -> None:
        from fastembed import TextEmbedding

        self.name = model
        self._model = TextEmbedding(model, cache_dir=str(cache_dir))

    def embed(self, texts: list[str]) -> NDArray[np.floating]:
        return np.array(list(self._model.embed(texts, batch_size=64)))
