"""Reconstrói a base a partir das fontes oficiais (RN-109).

    uv run python -m ipsis.ingestao --diploma CC
    uv run python -m ipsis.ingestao --todos
    uv run python -m ipsis.ingestao --diploma CC --usar-cache   # sem baixar de novo

Sai com código 2 se algum diploma tiver erros no relatório da ingestão.
"""

import argparse
import sys
from pathlib import Path

from ipsis.ingestao.catalogo import CATALOGO
from ipsis.ingestao.pipeline import IngestaoComErros, ingerir

RAIZ = Path(__file__).resolve().parents[4]
DIR_BASE = RAIZ / "dados" / "base"
DIR_CACHE = RAIZ / "dados" / "cache"
DIR_FONTES_PLANALTO = RAIZ / "dados" / "fontes" / "planalto"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ipsis.ingestao", description=__doc__)
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--diploma", choices=sorted(CATALOGO), help="ID do diploma")
    grupo.add_argument("--todos", action="store_true", help="todos os diplomas do catálogo")
    parser.add_argument("--usar-cache", action="store_true", help="reaproveita o bruto em cache")
    args = parser.parse_args(argv)

    ids = sorted(CATALOGO) if args.todos else [args.diploma]
    codigo = 0
    for diploma_id in ids:
        try:
            rel = ingerir(
                CATALOGO[diploma_id],
                DIR_BASE,
                DIR_CACHE,
                usar_cache=args.usar_cache,
                dir_fontes=DIR_FONTES_PLANALTO,
            )
        except IngestaoComErros as e:
            rel = e.relatorio
            print(
                f"{diploma_id}: base NÃO atualizada; veja relatorio_ingestao.json", file=sys.stderr
            )
        print(
            f"{diploma_id}: {rel.total_dispositivos} dispositivos {rel.por_status} | "
            f"excluídos de MP: {len(rel.excluidos_mp)} | "
            f"versões judiciais ignoradas: {rel.versoes_judiciais_ignoradas} | "
            f"sem data de alteração: {len(rel.sem_data_alteracao)} | "
            f"supressões fora de MP: {len(rel.supressoes_fora_de_mp)} | "
            f"rótulos ausentes: {len(rel.rotulos_ausentes)} | "
            f"revogados com filhos vigentes: {len(rel.revogados_com_filhos_vigentes)} | "
            f"artigo × caput (vale o caput): {len(rel.conflitos_artigo_caput)} | "
            f"deslocados: {len(rel.deslocados)} | "
            f"MP repetida pela lei: {len(rel.mp_repetidas_pela_lei)} | "
            f"em blocos de alteração: {len(rel.em_blocos_de_alteracao)} | "
            f"rótulos repetidos: {len(rel.rotulos_repetidos)} | "
            f"vigentes sem texto: {len(rel.vigentes_sem_texto)} | "
            f"artigos ausentes: {rel.artigos_ausentes} | "
            f"erros: {len(rel.erros)}"
        )
        for erro in rel.erros:
            print(f"  ERRO {erro}", file=sys.stderr)
        if rel.erros:
            codigo = 2
    return codigo


if __name__ == "__main__":
    sys.exit(main())
