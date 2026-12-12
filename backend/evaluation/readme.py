"""Evaluation numbers in the README (stage 9), taken from `relatorios/resumo.json` (RN-804).

The README has one block per language between `<!-- numeros:<lingua>:inicio -->` and
`<!-- numeros:<lingua>:fim -->`. After `evaluation.run`, rewrite the blocks:

    uv run python -m evaluation.readme
"""

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

EVALUATION_DIR = Path(__file__).resolve().parent
SUMMARY = EVALUATION_DIR / "relatorios" / "resumo.json"
README = EVALUATION_DIR.parents[1] / "README.md"

# The table rows are README text, one tuple per language.
LABELS = {
    "pt": (
        "| Métrica | Valor |",
        "Citações no conjunto de teste",
        "Estado e tipos de erro iguais ao rótulo-ouro",
        "Recall da extração",
        "Correções para o dispositivo do ouro / feitas",
        "Correções indevidas",
        "CORRIGIDA onde o ouro manda DIVERGENTE",
    ),
    "en": (
        "| Metric | Value |",
        "Citations in the test set",
        "State and error types matching the gold label",
        "Extraction recall",
        "Corrections to the gold provision / made",
        "Wrongful corrections",
        "CORRECTED where gold says DIVERGENT",
    ),
}


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def numbers_block(r: Mapping[str, Any], language: str) -> str:
    """RN-804: the headline table, with numbers from the summary only."""
    header, total, state, recall, corrections, wrongful, divergent = LABELS[language]
    c = r["correcoes"]
    return "\n".join(
        [
            header,
            "| --- | --- |",
            f"| {total} | {r['citacoes_ouro']} |",
            f"| {state} | {r['estado_certo']}/{r['citacoes_ouro']} |",
            f"| {recall} | {_pct(r['recall_extracao'])} |",
            f"| {corrections} | {c['corretas']}/{c['total']} |",
            f"| **{wrongful}** | **{r['correcoes_indevidas']['contagem']}** |",
            f"| {divergent} | {r['corrigida_onde_ouro_e_divergente']} |",
        ]
    )


def update(text: str, r: Mapping[str, Any]) -> str:
    for language in LABELS:
        start, end = f"<!-- numeros:{language}:inicio -->", f"<!-- numeros:{language}:fim -->"
        pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
        block = f"{start}\n{numbers_block(r, language)}\n{end}"
        text = pattern.sub(block.replace("\\", "\\\\"), text)
    return text


def main() -> int:
    r = json.loads(SUMMARY.read_text(encoding="utf-8"))
    before = README.read_text(encoding="utf-8")
    after = update(before, r)
    README.write_text(after, encoding="utf-8")
    print("README updated" if after != before else "README was already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
