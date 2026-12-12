"""RAG search (TEC-3: whole article) and candidate search (RN-405).

Synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

from pathlib import Path

import numpy as np
import pytest

from ipsis.rag.search import HybridSearch, article_text
from ipsis.validator.index import BaseIndex
from tests.test_validator import F_ART1, F_ART1_INC1, F_ART1_INC2, F_ART4, F_OTHER, _repo


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


class FakeEmbedder:
    """Fixed vectors: a text with one of the `words` points to axis 1; the rest, to axis 0."""

    name = "falso"

    def __init__(self, *words: str) -> None:
        self.words = words
        self.calls: list[int] = []

    def embed(self, texts: list[str]) -> np.ndarray:
        self.calls.append(len(texts))
        return np.array(
            [[0.0, 1.0] if any(p in t for p in self.words) else [1.0, 0.0] for t in texts]
        )


def test_rag_retrieves_whole_article_with_descendants(index: BaseIndex) -> None:
    search = HybridSearch(index)
    assert search.retrieve(F_ART1_INC1, 3)[0] == "CC:art1"
    text = article_text(index, "CC:art1")
    assert F_ART1 in text and F_ART1_INC1 in text and F_ART1_INC2 in text


def test_rag_does_not_retrieve_repealed_article_or_repealed_statute(index: BaseIndex) -> None:
    found = HybridSearch(index).retrieve(F_ART4, 10)
    assert "CC:art4" not in found and "CC_1916:art9" not in found


def test_rag_search_is_deterministic(index: BaseIndex) -> None:
    lookup = "o gato e a coruja"
    assert HybridSearch(index).retrieve(lookup, 5) == HybridSearch(index).retrieve(lookup, 5)


def test_rag_without_shared_word_retrieves_nothing_lexically(index: BaseIndex) -> None:
    assert HybridSearch(index).retrieve("xyzzy plugh", 5) == []


def test_rag_semantic_search_enters_the_fusion(index: BaseIndex) -> None:
    search = HybridSearch(index, FakeEmbedder("sintetico", "xyzzy"))
    # With no word in common with the base, only semantic search finds it: the "sintetico" articles.
    found = search.retrieve("xyzzy plugh", 2)
    assert found == ["CC:art8", "CC:art9"]


def test_rn405_search_keeps_to_the_statute(index: BaseIndex) -> None:
    search = HybridSearch(index)
    assert search.search(F_OTHER, "CPC")[0] == "CPC:art1"
    assert all(i.startswith("CC:") for i in search.search(F_OTHER, "CC"))


def test_rag_embeddings_stored_in_cache(index: BaseIndex, tmp_path: Path) -> None:
    e1 = FakeEmbedder("sintetico", "xyzzy")
    HybridSearch(index, e1, cache_dir=tmp_path)
    e2 = FakeEmbedder("sintetico", "xyzzy")
    b2 = HybridSearch(index, e2, cache_dir=tmp_path)
    assert e2.calls == []  # read from the cache
    b2.retrieve("sintetico", 1)
    assert e2.calls == [1]  # only the query
