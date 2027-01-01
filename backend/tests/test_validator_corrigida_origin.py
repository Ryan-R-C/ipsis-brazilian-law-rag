"""RN-501: only the RN-402 steps marked CORRIGIDA produce that state (3a, 3b, 5b and 5c).

Two guards: a static one over `src/ipsis`, which allows the state to be built only in the
functions of those steps, and a property over the evaluation set, which checks on each
CORRIGIDA result the facts of its step."""

import ast
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pytest

from evaluation.model import Case, GoldCitation, read_cases
from evaluation.run import CASES
from ipsis.assembly import build_validator
from ipsis.base.ids import canonical_id
from ipsis.config import load_config
from ipsis.domain import (
    CitationState,
    ErrorType,
    ProvisionStatus,
    ValidationResult,
    ValidationWarning,
)
from ipsis.validator.comparison import normalize_piece, normalize_quoted
from ipsis.validator.index import BaseIndex
from tests.conftest import FakeLookup

SRC = Path(__file__).resolve().parents[1] / "src" / "ipsis"
STATE = "CORRIGIDA"

# (file under `src/ipsis`, qualified name) of each function that may build the state, and what
# its docstring says about the RN-402 step it implements.
BUILDERS = {
    ("validator/validation.py", "Validator._step_3a"): "RN-402, step 3a",
    ("validator/validation.py", "Validator._step_5c"): "RN-402, step 5c",
    ("validator/validation.py", "Validator._correct_by_text"): "RN-402, steps 3b and 5b",
}


# --- Static guard ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Build:
    file: str
    line: int
    function: str  # qualified name, or "<module>"
    docstring: str


def _is_state(node: ast.AST) -> bool:
    """`CORRIGIDA`, `X.CORRIGIDA` or the string, which `CitationState(...)` also accepts."""
    if isinstance(node, ast.Name):
        return node.id == STATE and isinstance(node.ctx, ast.Load)
    if isinstance(node, ast.Attribute):
        return node.attr == STATE and isinstance(node.ctx, ast.Load)
    return isinstance(node, ast.Constant) and node.value == STATE


def _reads(tree: ast.Module) -> set[int]:
    """The nodes where naming the state only reads it: comparisons and `case` patterns, mapping
    keys and subscripts, the module alias `CORRIGIDA = ...` and the enum member itself."""
    found: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for side in (node.left, *node.comparators):
                literal = isinstance(side, ast.Tuple | ast.List | ast.Set)
                found += side.elts if literal else [side]
        elif isinstance(node, ast.MatchValue):
            found.append(node.value)
        elif isinstance(node, ast.Dict):
            found += [k for k in node.keys if k is not None]
        elif isinstance(node, ast.Subscript):
            found.append(node.slice)
    members = (s for c in tree.body if isinstance(c, ast.ClassDef) for s in c.body)
    for node in (*tree.body, *members):
        if isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == [STATE]:
            found.append(node.value)
    return {id(n) for n in found}


def _scan(root: Path) -> list[Build]:
    """Every place under `root` that uses the state other than to read it: an argument of a
    call (`ValidationResult`, `replace(..., state=...)`, any other), or a value that could reach
    one (assigned, returned, renamed on import)."""
    builds: list[Build] = []

    def visit(node: ast.AST, file: str, names: tuple[str, ...], doc: str, reads: set[int]) -> None:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            names = (*names, node.name)
            doc = ast.get_docstring(node) or ""
        renamed = isinstance(node, ast.alias) and node.name == STATE and node.asname is not None
        if renamed or (_is_state(node) and id(node) not in reads):
            line = getattr(node, "lineno", 0)
            builds.append(Build(file, line, ".".join(names) or "<module>", doc))
        for child in ast.iter_child_nodes(node):
            visit(child, file, names, doc, reads)

    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        visit(tree, path.relative_to(root).as_posix(), (), "", _reads(tree))
    return builds


def _unexpected(builds: list[Build]) -> list[str]:
    return [
        f"{b.file}:{b.line} builds CORRIGIDA in {b.function}, not an RN-402 step (RN-501)"
        for b in builds
        if (b.file, b.function) not in BUILDERS
    ]


def test_rn501_only_the_rn402_steps_build_corrigida() -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado." """
    builds = _scan(SRC)
    assert _unexpected(builds) == []
    # One build in each: a second one inside a step's function is also a new origin.
    assert Counter((b.file, b.function) for b in builds) == Counter(list(BUILDERS))
    for b in builds:
        assert BUILDERS[b.file, b.function] in b.docstring, f"{b.file}:{b.line} {b.function}"


_OTHER_BUILDERS = """\
from dataclasses import replace
from ipsis.domain import CitationState

CORRIGIDA = CitationState.CORRIGIDA
LABELS = {CitationState.CORRIGIDA: "x"}


def reads(r, counts):
    return r.state is CORRIGIDA or r.state in (CORRIGIDA,) or counts[CORRIGIDA]


def keyword(r):
    return replace(r, state=CitationState.CORRIGIDA)


def positional(c):
    return Result(c, CORRIGIDA)


class Later:
    def variable(self, c):
        state = CitationState.CORRIGIDA
        return Result(c, state)


def from_value(c):
    return Result(c, CitationState("CORRIGIDA"))
"""


def test_rn501_guard_names_a_new_builder_and_ignores_reads(tmp_path: Path) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado." """
    (tmp_path / "rag").mkdir()
    (tmp_path / "rag" / "new.py").write_text(_OTHER_BUILDERS, encoding="utf-8")
    lines = _OTHER_BUILDERS.splitlines()
    expected = [
        f"rag/new.py:{lines.index(line) + 1} builds CORRIGIDA in {function}, "
        "not an RN-402 step (RN-501)"
        for line, function in (
            ("    return replace(r, state=CitationState.CORRIGIDA)", "keyword"),
            ("    return Result(c, CORRIGIDA)", "positional"),
            ("        state = CitationState.CORRIGIDA", "Later.variable"),
            ('    return Result(c, CitationState("CORRIGIDA"))', "from_value"),
        )
    ]
    assert _unexpected(_scan(tmp_path)) == expected


# --- Behaviour over the evaluation set ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Corrected:
    case: Case
    gold: GoldCitation | None
    result: ValidationResult


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return read_cases(CASES)


@pytest.fixture(scope="module")
def corrected(base_index: BaseIndex, cases: list[Case]) -> list[Corrected]:
    """Every CORRIGIDA of the whole evaluation set, with the gold label of the same span."""
    validator = build_validator(base_index, FakeLookup(True), load_config())
    output = []
    for case in cases:
        gold = {(g.start, g.end): g for g in case.citations}
        for r in validator.validate_text(case.text):
            if r.state is CitationState.CORRIGIDA:
                output.append(Corrected(case, gold.get((r.citation.start, r.citation.end)), r))
    return output


def _full_text(index: BaseIndex, provision_id: str) -> str:
    """RN-404: own text followed by the descendants', from `parent_id` and `order`."""

    def inside(id_: str | None) -> bool:
        while id_ is not None and id_ != provision_id:
            id_ = index.provisions[id_].parent_id
        return id_ is not None

    statute_id = index.provisions[provision_id].statute_id
    subtree = sorted(
        (p for p in index.provisions.values() if p.statute_id == statute_id and inside(p.id)),
        key=lambda p: p.order,
    )
    return " ".join(normalize_piece(p.text) for p in subtree)


def _other_level_reading(cited: str, target: str) -> bool:
    """RN-305: the same path, except that one paragraph is read as a clause or the reverse."""
    written, read = cited.split("."), target.split(".")
    different = [(a, b) for a, b in zip(written, read, strict=False) if a != b]
    if len(written) != len(read) or len(different) != 1:
        return False
    a, b = (re.fullmatch(r"(par|inc)(\d+[A-Z]*)", segment) for segment in different[0])
    return bool(a and b) and {a[1], b[1]} == {"par", "inc"} and a[2] == b[2]


def _check_target_in_force(index: BaseIndex, target: str, where: str) -> None:
    line: str | None = target
    while line is not None:
        provision = index.provisions[line]
        assert provision.status is ProvisionStatus.IN_FORCE, f"{where}: {line}"
        line = provision.parent_id
    assert not index.statutes[index.provisions[target].statute_id].repealed, where


def test_rn501_every_corrigida_has_the_facts_of_its_rn402_step(
    base_index: BaseIndex, corrected: list[Corrected]
) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado." """
    min_words = load_config().min_quoted_text_words
    t3, t4, t5, t7 = ErrorType.T3, ErrorType.T4, ErrorType.T5, ErrorType.T7
    for item in corrected:
        r, c = item.result, item.result.citation
        where = f"{item.case.id} {c.span!r} {r.errors}"
        assert r.errors in ((t7,), (t3,), (t4,), (t5,), (t5, ErrorType.T6)), where
        correction = r.correction
        assert correction is not None, where  # RN-502
        assert correction.reason is r.errors[0], where
        assert correction.original and correction.new, where
        assert correction.original != correction.new, where
        assert correction.original == (c.quoted_text if correction.reason is t5 else c.span), where
        assert item.case.text[c.start : c.end] == c.span, where
        target = correction.provision_id
        assert target in base_index.provisions, where
        assert r.provision_id == target, where
        _check_target_in_force(base_index, target, where)

        # The cited provision comes from the gold label, not from the validator's reading.
        assert item.gold is not None and item.gold.cited_provision is not None, where
        cited = canonical_id(item.gold.cited_provision)
        same_statute = base_index.provisions[target].statute_id == cited.split(":")[0]
        if correction.reason is t7:  # 3a
            assert same_statute and _other_level_reading(cited, target), f"{where}: {target}"
            continue
        quoted = normalize_quoted(c.quoted_text or "")
        assert len(quoted.split()) >= min_words, where  # RN-404: 3b, 5b and 5c
        if cited in base_index.provisions:  # 5a would have decided
            assert quoted not in _full_text(base_index, cited), where
        if correction.reason is t5:  # 5c
            assert target == cited, f"{where}: {target}"
            assert normalize_piece(correction.new) in _full_text(base_index, cited), where
            amended = base_index.provisions[cited].amended_by is not None
            assert (ErrorType.T6 in r.errors) == amended, where
            assert (ValidationWarning.REDACAO_ALTERADA in r.warnings) == amended, where
        else:  # 3b and 5b
            assert target != cited, where
            assert same_statute == (correction.reason is t3), f"{where}: {target}"
            assert quoted in _full_text(base_index, target), f"{where}: {target}"


def test_rn501_the_evaluation_set_exercises_every_corrigida_step(
    base_index: BaseIndex, cases: list[Case], corrected: list[Corrected]
) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado."

    Without this, the property above could pass on an empty or one-sided set."""
    kinds = Counter(item.result.errors for item in corrected)
    gold = Counter(
        g.errors for case in cases for g in case.citations if g.state is CitationState.CORRIGIDA
    )
    assert set(kinds) == set(gold)
    assert {(ErrorType.T3,), (ErrorType.T4,), (ErrorType.T5,), (ErrorType.T7,)} <= set(kinds)
    assert (ErrorType.T5, ErrorType.T6) in kinds
    # T3 and T4 come from 3b (the cited provision does not exist) or 5b (it does).
    by_text = {
        canonical_id(item.gold.cited_provision) in base_index.provisions
        for item in corrected
        if item.gold and item.gold.cited_provision
        if item.result.errors in ((ErrorType.T3,), (ErrorType.T4,))
    }
    assert by_text == {False, True}, f"only one of 3b and 5b: {by_text}"
