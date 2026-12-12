"""Generates the injected-error set (RN-803) from the base.

uv run python -m evaluation.generator              # looks up in LexML only what is missing
uv run python -m evaluation.generator --sem-rede   # uses only the stored lookups
"""

import argparse
import sys
from pathlib import Path

from evaluation.composition import composition_problems, label_problems
from evaluation.generator.passages import GeneratorIndex
from evaluation.generator.transformations import Generator
from evaluation.model import Case, write_cases
from ipsis.base.lexml import LexmlResolver, StoredLookup
from ipsis.config import load_config

ROOT = Path(__file__).resolve().parents[3]
BASE_DIR = ROOT / "dados" / "base"
DATA_DIR = ROOT / "backend" / "evaluation" / "dados"
CASES_FILE = DATA_DIR / "injetados.jsonl"
LOOKUPS_FILE = DATA_DIR / "consultas_lexml.json"
SEED = "ipsis-etapa-3"  # data: changing it changes the whole set


def generate(
    per_type: int, *, offline: bool, seed: str = SEED
) -> tuple[list[Case], StoredLookup, Generator]:
    lookup = StoredLookup(LOOKUPS_FILE, None if offline else LexmlResolver())
    minimum = load_config().min_quoted_text_words
    generator = Generator(GeneratorIndex.load(BASE_DIR), lookup, seed, minimum)
    return generator.generate(per_type), lookup, generator


def main(argv: list[str] | None = None) -> int:
    config = load_config()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--por-tipo",
        dest="per_type",
        type=int,
        default=config.min_cases_per_type,
        help="cases per error type (RN-802)",
    )
    p.add_argument(
        "--sem-rede", dest="offline", action="store_true", help="only the stored LexML lookups"
    )
    args = p.parse_args(argv)

    cases, lookup, generator = generate(args.per_type, offline=args.offline)
    problems = composition_problems(cases, config.min_cases_per_type)
    problems += [p for c in cases for p in label_problems(c)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    write_cases(CASES_FILE, cases)
    lookup.save(generator.queried_urns)
    print(f"{len(cases)} cases in {CASES_FILE} ({lookup.new} new LexML lookups)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
