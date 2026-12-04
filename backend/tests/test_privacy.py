"""RN-701: failures are logged through `ipsis.privacy.log_failure`, which records only the
exception's type."""

import ast
import logging
from pathlib import Path

import pytest

from ipsis.privacy import log_failure

BACKEND = Path(__file__).resolve().parents[1]
# Log levels used for failures; `info` with counts (no text) stays allowed.
FAILURE_LEVELS = {"warning", "error", "exception", "critical"}
LOGGER_NAMES = {"log", "logger", "logging"}


def test_rn701_log_failure_records_only_the_exception_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "texto colado pelo usuário"
    logger = logging.getLogger("ipsis.test")
    with caplog.at_level(logging.WARNING, logger="ipsis.test"):
        try:
            raise ValueError(secret)
        except ValueError as exc:
            log_failure(logger, "falhou", exc)
            log_failure(logger, "falhou de novo", exc, level=logging.ERROR)
    assert [r.getMessage() for r in caplog.records] == [
        "falhou: ValueError",
        "falhou de novo: ValueError",
    ]
    assert [r.levelno for r in caplog.records] == [logging.WARNING, logging.ERROR]
    assert all(r.exc_info is None and secret not in r.getMessage() for r in caplog.records)


def _direct_failure_logs(path: Path) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        if any(k.arg == "exc_info" for k in node.keywords):
            found.append(f"{path.name}:{node.lineno} exc_info")
        f = node.func
        if (
            isinstance(f, ast.Attribute)
            and f.attr in FAILURE_LEVELS
            and isinstance(f.value, ast.Name)
            and f.value.id in LOGGER_NAMES
        ):
            found.append(f"{path.name}:{node.lineno} {f.value.id}.{f.attr}")
    return found


def test_rn701_failures_are_logged_only_through_the_helper() -> None:
    files = [*(BACKEND / "src").rglob("*.py"), *(BACKEND / "avaliacao").rglob("*.py")]
    found = [hit for p in files if p.name != "privacy.py" for hit in _direct_failure_logs(p)]
    assert found == []
