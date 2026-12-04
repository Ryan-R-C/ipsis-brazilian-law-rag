"""Package dependencies go one way (CLAUDE.md, coding standards): `dominio` ← `base` and
`citacoes` ← `validador` ← `rag` ← `api`; `ipsis.assembly` is the only composition root."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "ipsis"
EVALUATION = Path(__file__).resolve().parents[1] / "avaliacao"

# Package → packages of `ipsis` it must not import (directly or lazily).
FORBIDDEN = {
    "dominio": {"base", "citacoes", "validador", "rag", "api", "llm", "ingestao"},
    "base": {"citacoes", "validador", "rag", "api", "llm", "ingestao"},
    "citacoes": {"validador", "rag", "api", "ingestao"},
    "validador": {"rag", "api", "llm", "ingestao"},
    "rag": {"api", "ingestao"},
    "llm": {"validador", "rag", "api", "ingestao"},
    "ingestao": {"citacoes", "validador", "rag", "api", "llm"},
}


def _ipsis_imports(path: Path) -> set[str]:
    """Top-level `ipsis` packages imported by the file."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        for n in names:
            parts = n.split(".")
            if parts[0] == "ipsis" and len(parts) > 1:
                found.add(parts[1])
    return found


@pytest.mark.parametrize("package", sorted(FORBIDDEN))
def test_package_does_not_import_upper_layers(package: str) -> None:
    offenders = {
        f"{p.relative_to(SRC)} → {sorted(_ipsis_imports(p) & FORBIDDEN[package])}"
        for p in (SRC / package).rglob("*.py")
        if _ipsis_imports(p) & FORBIDDEN[package]
    }
    assert not offenders


def test_evaluation_imports_no_private_names_from_ipsis() -> None:
    """The evaluation scripts use `ipsis.assembly`, not private helpers of other modules."""
    offenders = []
    for p in EVALUATION.rglob("*.py"):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("ipsis"):
                offenders += [f"{p.name}: {a.name}" for a in node.names if a.name.startswith("_")]
    assert not offenders
