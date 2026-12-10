"""Rebuilds the base from the official sources (RN-109).

    uv run python -m ipsis.ingestion --diploma CC
    uv run python -m ipsis.ingestion --todos
    uv run python -m ipsis.ingestion --diploma CC --usar-cache   # without downloading again
    uv run python -m ipsis.ingestion --diploma CLT --sem-rede-lexml  # only the stored dates

In the Planalto statutes, the date of an amending norm written with the year only comes from
LexML (RN-107). The answers are kept in dados/fontes/lexml/datas_normas.json, versioned, and only
what is missing is looked up.

Exits with code 2 if any statute has errors in its ingestion report.
"""

import argparse
import sys
from pathlib import Path

from ipsis.base.lexml import LexmlResolver, StoredDates
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.pipeline import IngestionWithErrors, ingest

ROOT = Path(__file__).resolve().parents[4]
BASE_DIR = ROOT / "dados" / "base"
CACHE_DIR = ROOT / "dados" / "cache"
PLANALTO_SOURCES_DIR = ROOT / "dados" / "fontes" / "planalto"
LEXML_DATES = ROOT / "dados" / "fontes" / "lexml" / "datas_normas.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ipsis.ingestion", description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--diploma", dest="statute", choices=sorted(CATALOG), help="ID do diploma")
    group.add_argument(
        "--todos", dest="all_statutes", action="store_true", help="todos os diplomas do catálogo"
    )
    parser.add_argument(
        "--usar-cache", dest="use_cache", action="store_true", help="reaproveita o bruto em cache"
    )
    parser.add_argument(
        "--sem-rede-lexml",
        dest="no_lexml_network",
        action="store_true",
        help="datas das normas alteradoras só das respostas guardadas do LexML (RN-107)",
    )
    args = parser.parse_args(argv)
    dates = StoredDates(LEXML_DATES, None if args.no_lexml_network else LexmlResolver(pause=1.0))

    ids = sorted(CATALOG) if args.all_statutes else [args.statute]
    exit_code = 0
    for statute_id in ids:
        try:
            report = ingest(
                CATALOG[statute_id],
                BASE_DIR,
                CACHE_DIR,
                use_cache=args.use_cache,
                sources_dir=PLANALTO_SOURCES_DIR,
                lexml_dates=dates,
            )
        except IngestionWithErrors as e:
            report = e.report
            print(
                f"{statute_id}: base NÃO atualizada; veja relatorio_ingestao.json", file=sys.stderr
            )
        print(
            f"{statute_id}: {report.total_provisions} dispositivos {report.by_status} | "
            f"excluídos de MP: {len(report.excluded_mp)} | "
            f"versões judiciais ignoradas: {report.ignored_judicial_versions} | "
            f"sem data de alteração: {len(report.no_amendment_date)} | "
            f"datas pelo LexML: {len(report.dates_from_lexml)} | "
            f"supressões fora de MP: {len(report.suppressions_outside_mp)} | "
            f"rótulos ausentes: {len(report.missing_labels)} | "
            f"revogados com filhos vigentes: {len(report.repealed_with_children_in_force)} | "
            f"artigo × caput (vale o caput): {len(report.article_caput_conflicts)} | "
            f"deslocados: {len(report.moved)} | "
            f"MP repetida pela lei: {len(report.mp_repeated_by_law)} | "
            f"em blocos de alteração: {len(report.in_amendment_blocks)} | "
            f"rótulos repetidos: {len(report.repeated_labels)} | "
            f"vigentes sem texto: {len(report.in_force_without_text)} | "
            f"artigos ausentes: {report.missing_articles} | "
            f"erros: {len(report.errors)}"
        )
        for error in report.errors:
            print(f"  ERRO {error}", file=sys.stderr)
        if report.errors:
            exit_code = 2
        if dates.new:
            dates.save()
    if dates.new or dates.failures or dates.inconclusive:
        print(
            f"LexML: {dates.new} datas consultadas, {dates.failures} sem resposta, "
            f"{dates.inconclusive} sem confirmar a norma"
        )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
