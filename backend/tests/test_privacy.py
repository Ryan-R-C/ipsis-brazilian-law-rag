"""RN-701: failures are logged through `ipsis.privacy.log_failure`, which records only the
exception's type."""

import ast
import logging
from pathlib import Path

import pytest

from ipsis.privacy import log_failure

BACKEND = Path(__file__).resolve().parents[1]
# Logger methods that record a failure. `info` and `debug` stay allowed, but only with a constant
# format and no exception or text argument (counts, as in the RAG index).
FAILURE_METHODS = {"warning", "error", "exception", "critical", "log"}
QUIET_METHODS = {"info", "debug"}
FORBIDDEN_KEYWORDS = {"exc_info", "stack_info"}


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


def _is_logger(node: ast.expr) -> bool:
    """`log`, `_log`, `LOG`, `self.logger`, `logging`, `logging.getLogger(...)`."""
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Attribute) and node.func.attr == "getLogger"
    name = node.id if isinstance(node, ast.Name) else getattr(node, "attr", "")
    return "log" in name.lower()


def _quiet_args_ok(call: ast.Call) -> bool:
    """`info`/`debug`: a constant format, and arguments that are not names of exceptions or
    text: only calls such as `len(...)` and constants."""
    first, *rest = call.args or [None]
    return isinstance(first, ast.Constant) and all(
        isinstance(a, ast.Constant | ast.Call) for a in rest
    )


def _problems(path: Path) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        where = f"{path.name}:{node.lineno}"
        if any(k.arg in FORBIDDEN_KEYWORDS for k in node.keywords):
            found.append(f"{where} exc_info/stack_info")
        f = node.func
        if isinstance(f, ast.Name) and f.id == "log_failure":
            # `what` must be a constant: the helper trusts it not to carry user text.
            what = node.args[1] if len(node.args) > 1 else None
            if not (isinstance(what, ast.Constant) and isinstance(what.value, str)):
                found.append(f"{where} log_failure with a non-constant message")
        elif isinstance(f, ast.Attribute) and _is_logger(f.value):
            if f.attr in FAILURE_METHODS:
                found.append(f"{where} direct .{f.attr}")
            elif f.attr in QUIET_METHODS and not _quiet_args_ok(node):
                found.append(f"{where} .{f.attr} with non-constant arguments")
    return found


def test_rn701_failures_are_logged_only_through_the_helper() -> None:
    files = [*(BACKEND / "src").rglob("*.py"), *(BACKEND / "evaluation").rglob("*.py")]
    found = [hit for p in files if p.name != "privacy.py" for hit in _problems(p)]
    assert found == []


def test_rn701_scan_flags_the_ways_text_could_reach_a_log(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        "def f(log, _log, self, logging, texto, e):\n"
        "    log.warning('x %s', texto)\n"
        "    _log.error('x')\n"
        "    self.logger.exception('x')\n"
        "    logging.getLogger(__name__).critical('x')\n"
        "    log.log(30, 'x')\n"
        "    log.info('x %s', texto)\n"
        "    log.debug('x', exc_info=True)\n"
        "    log_failure(log, f'x {texto}', e)\n"
        "    log.info('ok %d', len(texto))\n"
        "    log_failure(log, 'ok', e)\n",
        encoding="utf-8",
    )
    assert [p.split(" ", 1)[0] for p in _problems(sample)] == [
        f"sample.py:{n}" for n in (2, 3, 4, 5, 6, 7, 8, 9)
    ]
