"""Package dependencies go one way (CLAUDE.md, coding standards): `domain` ← `base` and
`citations` ← `validator` ← `rag` ← `api`; `ipsis.assembly` is the only composition root."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "ipsis"
EVALUATION = Path(__file__).resolve().parents[1] / "evaluation"

# Package → packages of `ipsis` it must not import (directly or lazily).
FORBIDDEN = {
    "domain": {"base", "citations", "validator", "rag", "api", "llm", "ingestion", "environment"},
    "base": {"citations", "validator", "rag", "api", "llm", "ingestion", "environment"},
    "citations": {"validator", "rag", "api", "ingestion", "environment"},
    # RN-401: no clock, no settings; the date counts from the base.
    "validator": {"rag", "api", "llm", "ingestion", "environment", "clock"},
    "rag": {"api", "ingestion"},
    "llm": {"validator", "rag", "api", "ingestion"},
    "ingestion": {"citations", "validator", "rag", "api", "llm"},
}
# Only entry points (`__main__.py`, `api.main.create_default_app`) may reach the composition root.
for _package in FORBIDDEN:
    FORBIDDEN[_package] = FORBIDDEN[_package] | {"assembly"}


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
    assert (SRC / package).is_dir(), f"package {package} does not exist: update FORBIDDEN"
    offenders = {}
    for p in (SRC / package).rglob("*.py"):
        forbidden = FORBIDDEN[package] - ({"assembly"} if p.name == "__main__.py" else set())
        if bad := _ipsis_imports(p) & forbidden:
            offenders[str(p.relative_to(SRC))] = sorted(bad)
    assert not offenders


def test_evaluation_imports_no_private_names_from_ipsis() -> None:
    """The evaluation scripts use `ipsis.assembly`, not private helpers of other modules."""
    offenders = []
    for p in EVALUATION.rglob("*.py"):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("ipsis"):
                offenders += [f"{p.name}: {a.name}" for a in node.names if a.name.startswith("_")]
    assert not offenders
