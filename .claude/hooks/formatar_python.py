"""Claude Code PostToolUse hook: formats and lints with ruff the .py edited in backend/.

Does nothing if the file is not a .py inside backend/, if backend/pyproject.toml
does not exist yet or if uv is not installed. When lint errors remain, it exits
with code 2 so that Claude Code shows the output to Claude, which fixes them.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    try:
        evento = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    caminho = (evento.get("tool_input") or {}).get("file_path")
    if not caminho or not caminho.endswith(".py"):
        return 0

    raiz = Path(os.environ.get("CLAUDE_PROJECT_DIR") or evento.get("cwd") or ".").resolve()
    backend = raiz / "backend"
    arquivo = Path(caminho)
    if not arquivo.is_absolute():
        arquivo = raiz / arquivo
    arquivo = arquivo.resolve()

    if not (backend / "pyproject.toml").exists() or backend not in arquivo.parents:
        return 0
    if not arquivo.exists() or shutil.which("uv") is None:
        return 0

    base = ["uv", "run", "--project", str(backend), "ruff"]

    def ruff(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*base, *args, str(arquivo)], cwd=backend, capture_output=True, text=True
        )

    lint = ruff("check", "--fix")
    ruff("format")
    if lint.returncode != 0:
        lint = ruff("check")  # positions updated after formatting
    if lint.returncode != 0:
        print(f"ruff found problems in {arquivo.relative_to(raiz)}:", file=sys.stderr)
        print((lint.stdout + lint.stderr).strip(), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
