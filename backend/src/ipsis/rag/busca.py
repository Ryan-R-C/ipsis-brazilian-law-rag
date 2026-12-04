"""Busca do RAG sobre a base (TEC-3: a unidade é o artigo inteiro, com seus descendentes).

Busca lexical (BM25) e semântica (embeddings locais) combinadas por fusão de postos (RRF).
Determinística: mesma base, mesma consulta, mesma ordem; empate desfeito pelo ID. Serve também
de `BuscaAfirmacao` ao validador (RN-405), em que só ordena candidatos.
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

_PALAVRA = re.compile(r"\w{2,}")
_K1, _B = 1.5, 0.75  # BM25
_RRF = 60  # fusão de postos (Cormack et al., 2009)
CANDIDATOS_DA_BUSCA = 5  # RN-405: o validador corta em MAX_CANDIDATOS


class Embutidor(Protocol):
    """Embeddings locais. Cada linha é o vetor de um texto."""

    nome: str

    def embutir(self, textos: list[str]) -> NDArray[np.floating]: ...


def texto_do_artigo(indice: IndiceBase, artigo_id: str) -> str:
    """O artigo com os descendentes, uma linha por dispositivo ("rótulo texto"), na ordem da
    base. Texto oficial, sem nada acrescentado."""
    linhas = []
    pilha = [artigo_id]
    while pilha:
        atual = pilha.pop()
        d = indice.dispositivos[atual]
        linhas.append(f"{d.rotulo} {d.texto}".strip())
        pilha.extend(reversed(indice.filhos.get(atual, [])))
    return "\n".join(linhas)


def _palavras(texto: str) -> list[str]:
    return _PALAVRA.findall(dobrar(texto))


def _normalizar(m: NDArray[np.floating]) -> NDArray[np.float32]:
    m = np.asarray(m, dtype=np.float32)
    normas = np.linalg.norm(m, axis=1, keepdims=True)
    normas[normas == 0] = 1.0
    saida: NDArray[np.float32] = m / normas
    return saida


class BuscaHibrida:
    def __init__(
        self,
        indice: IndiceBase,
        embutidor: Embutidor | None = None,
        *,
        dir_cache: Path | None = None,
    ) -> None:
        self.indice = indice
        self.embutidor = embutidor
        # Só artigos vigentes de diplomas vigentes: o RAG não deve citar o que não vale mais.
        self.ids = [
            a
            for diploma_id in sorted(indice.artigos)
            if not indice.diplomas[diploma_id].revogado
            for a in indice.artigos[diploma_id]
            if indice.dispositivos[a].status is StatusDispositivo.VIGENTE
        ]
        self.textos = [texto_do_artigo(indice, a) for a in self.ids]
        self._diploma = np.array([indice.dispositivos[a].diploma_id for a in self.ids])
        self._bm25_indexar()
        self._vetores = self._embeddings(dir_cache) if embutidor is not None else None

    # --- BM25 -------------------------------------------------------------------------------

    def _bm25_indexar(self) -> None:
        self._freqs = [Counter(_palavras(t)) for t in self.textos]
        self._tamanhos = np.array([sum(f.values()) for f in self._freqs], dtype=np.float64)
        self._media = float(self._tamanhos.mean()) if len(self._tamanhos) else 0.0
        self._postings: dict[str, list[tuple[int, int]]] = {}
        for i, f in enumerate(self._freqs):
            for palavra, n in f.items():
                self._postings.setdefault(palavra, []).append((i, n))
        total = len(self.ids)
        self._idf = {
            p: math.log(1 + (total - len(docs) + 0.5) / (len(docs) + 0.5))
            for p, docs in self._postings.items()
        }

    def _bm25(self, consulta: str) -> NDArray[np.float64]:
        notas = np.zeros(len(self.ids))
        for palavra in set(_palavras(consulta)):
            idf = self._idf.get(palavra)
            if idf is None:
                continue
            for i, n in self._postings[palavra]:
                norma = 1 - _B + _B * self._tamanhos[i] / self._media
                notas[i] += idf * n * (_K1 + 1) / (n + _K1 * norma)
        return notas

    # --- Embeddings ---------------------------------------------------------------------------

    def _embeddings(self, dir_cache: Path | None) -> NDArray[np.float32]:
        assert self.embutidor is not None
        arquivo = None
        if dir_cache is not None:
            h = hashlib.sha256(self.embutidor.nome.encode())
            for i, t in zip(self.ids, self.textos, strict=True):
                h.update(f"\0{i}\0{t}".encode())
            arquivo = dir_cache / f"embeddings-{h.hexdigest()[:16]}.npy"
            if arquivo.exists():
                return np.load(arquivo)  # type: ignore[no-any-return]
        log.info("calculando embeddings de %d artigos", len(self.ids))
        vetores = _normalizar(self.embutidor.embutir(self.textos))
        if arquivo is not None:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            np.save(arquivo, vetores)
        return vetores

    # --- Consulta -----------------------------------------------------------------------------

    def _ordenar(self, notas: NDArray[np.float64], validos: NDArray[np.bool_]) -> list[int]:
        idx = [int(i) for i in np.flatnonzero(validos & (notas > 0))]
        return sorted(idx, key=lambda i: (-notas[i], self.ids[i]))

    def recuperar(self, consulta: str, k: int, diploma_id: str | None = None) -> list[str]:
        """Os `k` artigos mais próximos da consulta (fusão RRF da busca lexical e semântica)."""
        validos = (
            np.ones(len(self.ids), dtype=bool)
            if diploma_id is None
            else self._diploma == diploma_id
        )
        postos: list[list[int]] = [self._ordenar(self._bm25(consulta), validos)]
        if self.embutidor is not None and self._vetores is not None:
            q = _normalizar(self.embutidor.embutir([consulta]))[0]
            cos = self._vetores @ q
            idx = [int(i) for i in np.flatnonzero(validos)]
            postos.append(sorted(idx, key=lambda i: (-float(cos[i]), self.ids[i])))
        fusao: dict[int, float] = {}
        for lista in postos:
            for posto, i in enumerate(lista):
                fusao[i] = fusao.get(i, 0.0) + 1.0 / (_RRF + posto + 1)
        ordem = sorted(fusao, key=lambda i: (-fusao[i], self.ids[i]))
        return [self.ids[i] for i in ordem[:k]]

    def buscar(self, frase: str, diploma_id: str) -> list[str]:
        """RN-405 (`BuscaAfirmacao`): a frase da afirmação no mesmo diploma."""
        return self.recuperar(frase, CANDIDATOS_DA_BUSCA, diploma_id)

    def textos_de(self, ids: Iterable[str]) -> list[tuple[str, str]]:
        return [(i, texto_do_artigo(self.indice, i)) for i in ids]


class EmbutidorFastembed:
    """Embeddings locais com o fastembed (ONNX). O modelo é baixado uma vez para `dir_cache`."""

    def __init__(self, modelo: str, dir_cache: Path) -> None:
        from fastembed import TextEmbedding

        self.nome = modelo
        self._modelo = TextEmbedding(modelo, cache_dir=str(dir_cache))

    def embutir(self, textos: list[str]) -> NDArray[np.floating]:
        return np.array(list(self._modelo.embed(textos, batch_size=64)))
