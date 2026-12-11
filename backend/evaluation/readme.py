"""Números da avaliação no README (etapa 9), tirados de `relatorios/resumo.json` (RN-804).

O README tem um bloco por língua entre `<!-- numeros:<lingua>:inicio -->` e
`<!-- numeros:<lingua>:fim -->`. Depois de `evaluation.run`, regrave os blocos:

    uv run python -m evaluation.readme
"""

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DIR_AVALIACAO = Path(__file__).resolve().parent
RESUMO = DIR_AVALIACAO / "relatorios" / "resumo.json"
README = DIR_AVALIACAO.parents[1] / "README.md"

ROTULOS = {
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


def bloco_numeros(r: Mapping[str, Any], lingua: str) -> str:
    """RN-804: a tabela da manchete, só com números do resumo."""
    cab, total, estado, recall, correcoes, indevidas, divergente = ROTULOS[lingua]
    c = r["correcoes"]
    return "\n".join(
        [
            cab,
            "| --- | --- |",
            f"| {total} | {r['citacoes_ouro']} |",
            f"| {estado} | {r['estado_certo']}/{r['citacoes_ouro']} |",
            f"| {recall} | {_pct(r['recall_extracao'])} |",
            f"| {correcoes} | {c['corretas']}/{c['total']} |",
            f"| **{indevidas}** | **{r['correcoes_indevidas']['contagem']}** |",
            f"| {divergente} | {r['corrigida_onde_ouro_e_divergente']} |",
        ]
    )


def atualizar(texto: str, r: Mapping[str, Any]) -> str:
    for lingua in ROTULOS:
        inicio, fim = f"<!-- numeros:{lingua}:inicio -->", f"<!-- numeros:{lingua}:fim -->"
        padrao = re.compile(re.escape(inicio) + r".*?" + re.escape(fim), re.DOTALL)
        novo = f"{inicio}\n{bloco_numeros(r, lingua)}\n{fim}"
        texto = padrao.sub(novo.replace("\\", "\\\\"), texto)
    return texto


def main() -> int:
    r = json.loads(RESUMO.read_text(encoding="utf-8"))
    antes = README.read_text(encoding="utf-8")
    depois = atualizar(antes, r)
    README.write_text(depois, encoding="utf-8")
    print("README atualizado" if depois != antes else "README já estava em dia")
    return 0


if __name__ == "__main__":
    sys.exit(main())
