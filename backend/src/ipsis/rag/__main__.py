"""Pré-calcula os embeddings da base para o RAG: `uv run python -m ipsis.rag`.

Sem isso, a API calcula na primeira subida (cerca de um minuto e meio). O modelo e os vetores
ficam em `dados/cache/` (fora do git) e são recalculados quando a base muda.
"""

import logging

from ipsis.api.ambiente import AmbienteApi, carregar_ambiente
from ipsis.base.repositorio import SqliteRepositorio
from ipsis.rag.busca import BuscaHibrida, EmbutidorFastembed
from ipsis.validador.indice import IndiceBase


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        ambiente = carregar_ambiente()
    except Exception:
        ambiente = AmbienteApi("-")  # o provedor só importa para a API (RN-702)
    indice = IndiceBase(SqliteRepositorio.construir(ambiente.dir_base))
    embutidor = EmbutidorFastembed(ambiente.modelo_embeddings, ambiente.dir_cache / "modelos")
    busca = BuscaHibrida(indice, embutidor, dir_cache=ambiente.dir_cache / "rag")
    print(f"{len(busca.ids)} artigos indexados com {ambiente.modelo_embeddings}")


if __name__ == "__main__":
    main()
