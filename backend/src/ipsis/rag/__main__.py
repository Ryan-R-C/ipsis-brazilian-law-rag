"""Precomputes the RAG embeddings of the base: `uv run python -m ipsis.rag`.

Without it, the API computes them on first start (about a minute and a half). The model and the
vectors live in `dados/cache/` (outside git) and are recomputed when the base changes.
"""

import logging

from ipsis.assembly import build_index
from ipsis.environment import Environment, load_environment
from ipsis.rag.busca import BuscaHibrida, EmbutidorFastembed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        env = load_environment()
    except Exception:
        env = Environment("-")  # the provider only matters for the API (RN-702)
    index = build_index(env.base_dir)
    embedder = EmbutidorFastembed(env.embedding_model, env.cache_dir / "modelos")
    search = BuscaHibrida(index, embedder, dir_cache=env.cache_dir / "rag")
    print(f"{len(search.ids)} artigos indexados com {env.embedding_model}")


if __name__ == "__main__":
    main()
