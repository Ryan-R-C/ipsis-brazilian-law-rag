"""Gera o conjunto de erros injetados (RN-803) a partir da base.

uv run python -m avaliacao.gerador              # consulta o LexML só para o que falta
uv run python -m avaliacao.gerador --sem-rede   # usa só as consultas guardadas
"""

import argparse
import sys
from pathlib import Path

from avaliacao.composicao import problemas_de_composicao, problemas_de_rotulo
from avaliacao.gerador.lexml import ConsultaGuardada, ResolverLexml
from avaliacao.gerador.transformacoes import Gerador
from avaliacao.gerador.trechos import IndiceBase
from avaliacao.modelo import Caso, gravar_casos
from ipsis.config import carregar_config

RAIZ = Path(__file__).resolve().parents[3]
DIR_BASE = RAIZ / "dados" / "base"
DIR_DADOS = RAIZ / "backend" / "avaliacao" / "dados"
ARQ_CASOS = DIR_DADOS / "injetados.jsonl"
ARQ_CONSULTAS = DIR_DADOS / "consultas_lexml.json"
SEMENTE = "ipsis-etapa-3"


def gerar(
    por_tipo: int, *, sem_rede: bool, semente: str = SEMENTE
) -> tuple[list[Caso], ConsultaGuardada, Gerador]:
    consulta = ConsultaGuardada(ARQ_CONSULTAS, None if sem_rede else ResolverLexml())
    minimo = carregar_config().min_palavras_texto_citado
    gerador = Gerador(IndiceBase.carregar(DIR_BASE), consulta, semente, minimo)
    return gerador.gerar(por_tipo), consulta, gerador


def main(argv: list[str] | None = None) -> int:
    config = carregar_config()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--por-tipo", type=int, default=config.min_casos_por_tipo)
    p.add_argument("--sem-rede", action="store_true")
    args = p.parse_args(argv)

    casos, consulta, gerador = gerar(args.por_tipo, sem_rede=args.sem_rede)
    problemas = problemas_de_composicao(casos, config.min_casos_por_tipo)
    problemas += [p for c in casos for p in problemas_de_rotulo(c)]
    if problemas:
        print("\n".join(problemas), file=sys.stderr)
        return 1
    gravar_casos(ARQ_CASOS, casos)
    consulta.gravar(gerador.urns_consultadas)
    print(f"{len(casos)} casos em {ARQ_CASOS} ({consulta.novas} consultas novas ao LexML)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
