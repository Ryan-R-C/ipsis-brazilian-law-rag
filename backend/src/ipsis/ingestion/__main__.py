"""Rebuilds the base from the official sources (RN-109).

    uv run python -m ipsis.ingestion --diploma CC
    uv run python -m ipsis.ingestion --todos
    uv run python -m ipsis.ingestion --diploma CC --usar-cache   # without downloading again
    uv run python -m ipsis.ingestion --diploma CLT --sem-rede-lexml  # only the stored dates

In the Planalto statutes, the date of an amending norm written with the year only comes from
LexML (RN-107). The answers are kept in dados/fontes/lexml/datas_normas.json, versioned, and only
what is missing is looked up.

Exits with code 2 if any statute has errors in its ingestion report. With --todos, a statute
whose source stops its ingestion (divergent metadata, invalid cache or local source, unofficial
URL) is reported, the others are still rebuilt, and the command also exits with code 2.
"""

import argparse
import sys
from pathlib import Path

from ipsis.base.lexml import LexmlResolver, StoredDates
from ipsis.ingestion.catalog import CATALOG
from ipsis.ingestion.collection import InvalidCache, InvalidLocalSource
from ipsis.ingestion.common import DivergentMetadata
from ipsis.ingestion.pipeline import IngestionWithErrors, ingest
from ipsis.official_sources import UnofficialSource

ROOT = Path(__file__).resolve().parents[4]
BASE_DIR = ROOT / "dados" / "base"
CACHE_DIR = ROOT / "dados" / "cache"
PLANALTO_SOURCES_DIR = ROOT / "dados" / "fontes" / "planalto"
LEXML_DATES = ROOT / "dados" / "fontes" / "lexml" / "datas_normas.json"

# Failures that concern one statute's source (RN-103, RN-104). Anything else stops the command:
# a programming error, and also a network failure or a corrupt source file.
STATUTE_STOPS = (DivergentMetadata, InvalidCache, InvalidLocalSource, UnofficialSource)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ipsis.ingestion", description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--diploma", dest="statute", choices=sorted(CATALOG), help="statute ID")
    group.add_argument(
        "--todos", dest="all_statutes", action="store_true", help="every statute in the catalog"
    )
    parser.add_argument(
        "--usar-cache", dest="use_cache", action="store_true", help="reuse the cached raw source"
    )
    parser.add_argument(
        "--sem-rede-lexml",
        dest="no_lexml_network",
        action="store_true",
        help="amending-norm dates only from the stored LexML answers (RN-107)",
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
            print(f"{statute_id}: base NOT updated; see relatorio_ingestao.json", file=sys.stderr)
        except STATUTE_STOPS as e:
            if not args.all_statutes:
                raise
            # RN-701: the type only. The detail comes with --diploma, which does not catch it.
            print(f"{statute_id}: base NOT updated ({type(e).__name__})", file=sys.stderr)
            exit_code = 2
            continue
        print(
            f"{statute_id}: {report.total_provisions} provisions {report.by_status} | "
            f"excluded MP nodes: {len(report.excluded_mp)} | "
            f"ignored court-decision versions: {report.ignored_judicial_versions} | "
            f"no amendment date: {len(report.no_amendment_date)} | "
            f"dates from LexML: {len(report.dates_from_lexml)} | "
            f"suppressions outside MP: {len(report.suppressions_outside_mp)} | "
            f"missing labels: {len(report.missing_labels)} | "
            f"repealed with children in force: {len(report.repealed_with_children_in_force)} | "
            f"article × caput (caput prevails): {len(report.article_caput_conflicts)} | "
            f"moved: {len(report.moved)} | "
            f"MP repeated by the law: {len(report.mp_repeated_by_law)} | "
            f"in amendment blocks: {len(report.in_amendment_blocks)} | "
            f"repeated labels: {len(report.repeated_labels)} | "
            f"in force without text: {len(report.in_force_without_text)} | "
            f"missing articles: {report.missing_articles} | "
            f"errors: {len(report.errors)}"
        )
        for error in report.errors:
            print(f"  ERROR {error}", file=sys.stderr)
        if report.errors:
            exit_code = 2
        if dates.new:
            dates.save()
    if dates.new or dates.failures or dates.inconclusive:
        print(
            f"LexML: {dates.new} dates looked up, {dates.failures} without an answer, "
            f"{dates.inconclusive} without confirming the norm"
        )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
