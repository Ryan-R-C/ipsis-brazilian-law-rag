"""RN-501: only the RN-402 steps marked CORRIGIDA produce that state (3a, 3b, 5b and 5c).

Two guards: a static one over `src/ipsis`, which allows the state to be built only in the
functions of those steps, and a property over the evaluation set, which checks on each
CORRIGIDA result the facts of its step.

Blind spots of the static guard: a dynamic lookup (`CitationState(value)` with a variable,
`next(s for s in CitationState ...)`), a state that goes through a `for` over a literal,
`replace` of other fields of an existing CORRIGIDA result, and fields passed as `**changes`."""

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
from ipsis.validator.comparison import normalize_piece, normalize_quoted, similarity
from ipsis.validator.index import BaseIndex
from tests.conftest import FakeLookup

SRC = Path(__file__).resolve().parents[1] / "src" / "ipsis"
STATE = "CORRIGIDA"
# Keywords of `replace` that redirect a correction after it was built.
REDIRECTS = ("correction", "provision_id", "citation")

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
    what: str  # the state, a `Correction` or a redirecting `replace`


def _name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def _is_state(node: ast.AST) -> bool:
    """`CORRIGIDA`, `X.CORRIGIDA` or the string, as in `CitationState["CORRIGIDA"]`."""
    if isinstance(node, ast.Name | ast.Attribute):
        return _name(node) == STATE and isinstance(node.ctx, ast.Load)
    return isinstance(node, ast.Constant) and node.value == STATE


def _elements(node: ast.expr) -> list[ast.expr]:
    return node.elts if isinstance(node, ast.Tuple | ast.List | ast.Set) else [node]


def _node_reads(node: ast.AST) -> list[ast.expr]:
    """The parts of `node` that only read the state they name."""
    if isinstance(node, ast.Compare):
        return [e for side in (node.left, *node.comparators) for e in _elements(side)]
    if isinstance(node, ast.MatchValue):
        return [node.value]
    if isinstance(node, ast.Dict):
        return [k for k in node.keys if k is not None]
    if isinstance(node, ast.DictComp):
        return [node.key]
    if isinstance(node, ast.Subscript):
        if _name(node.value) == "Literal":
            return _elements(node.slice)
        # `counts[CORRIGIDA]` reads; `CitationState["CORRIGIDA"]` looks the member up.
        return [node.slice] if isinstance(node.slice, ast.Name | ast.Attribute) else []
    if isinstance(node, ast.FormattedValue):
        return [node.value]
    if isinstance(node, ast.For | ast.AsyncFor | ast.comprehension):
        return _elements(node.iter)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return node.args[:1] if node.func.attr == "get" else []  # the key, not the default
    return []


def _reads(tree: ast.Module) -> set[int]:
    """`_node_reads`, plus the module or class alias `CORRIGIDA = ...` (annotated or not), which
    is also how the enum declares the member."""
    found = [e for node in ast.walk(tree) for e in _node_reads(node)]
    members = (s for c in tree.body if isinstance(c, ast.ClassDef) for s in c.body)
    for node in (*tree.body, *members):
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if [ast.unparse(t) for t in targets] == [STATE]:
                found.append(node.value)
    return {id(n) for n in found}


def _built(node: ast.AST, reads: set[int]) -> str | None:
    """What `node` builds, if anything. A literal `None` clears a field and redirects nothing
    (`demote_correction`)."""
    renamed = isinstance(node, ast.alias) and node.name == STATE and node.asname is not None
    if renamed or (_is_state(node) and id(node) not in reads):
        return "CORRIGIDA"
    if not isinstance(node, ast.Call):
        return None
    if _name(node.func) == "Correction":
        return "a Correction"
    if _name(node.func) != "replace":
        return None
    redirected = [
        k.arg
        for k in node.keywords
        if k.arg in REDIRECTS and not (isinstance(k.value, ast.Constant) and k.value.value is None)
    ]
    return f"a replace of {', '.join(redirected)}" if redirected else None


def _scan(root: Path) -> list[Build]:
    """Every place under `root` that uses the state other than to read it (an argument of a
    call, or a value that could reach one), constructs a `Correction` or redirects a result."""
    builds: list[Build] = []

    def visit(node: ast.AST, file: str, names: tuple[str, ...], doc: str, reads: set[int]) -> None:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            names = (*names, node.name)
            doc = ast.get_docstring(node) or ""
        what = _built(node, reads)
        if what is not None:
            line = getattr(node, "lineno", 0)
            builds.append(Build(file, line, ".".join(names) or "<module>", doc, what))
        for child in ast.iter_child_nodes(node):
            visit(child, file, names, doc, reads)

    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        visit(tree, path.relative_to(root).as_posix(), (), "", _reads(tree))
    return sorted(builds, key=lambda b: (b.file, b.line))


def _unexpected(builds: list[Build]) -> list[str]:
    """One message, with file and line, for each build outside the RN-402 functions."""
    return [
        f"{b.file}:{b.line} builds {b.what} in {b.function}, not an RN-402 step (RN-501)"
        for b in builds
        if (b.file, b.function) not in BUILDERS
    ]


def test_rn501_only_the_rn402_steps_build_corrigida() -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado."

    Checks that `src/ipsis` builds the state, its `Correction` and any redirect of one only in
    the functions of those steps."""
    builds = _scan(SRC)
    assert _unexpected(builds) == []
    # One build in each: a second one inside a step's function is also a new origin.
    states = [b for b in builds if b.what == STATE]
    assert Counter((b.file, b.function) for b in states) == Counter(list(BUILDERS))
    for b in states:
        assert BUILDERS[b.file, b.function] in b.docstring, f"{b.file}:{b.line} {b.function}"


_OTHER_BUILDERS = """\
from dataclasses import replace
from typing import Final, Literal
from ipsis.domain import CitationState

CORRIGIDA: Final = CitationState.CORRIGIDA
LABELS = {CitationState.CORRIGIDA: "x"}
Kind = Literal["CORRIGIDA", "CONFERIDA"]


def reads(r, counts):
    for state in (CORRIGIDA,):
        print(f"{CORRIGIDA}", counts.get(CORRIGIDA), {CORRIGIDA: n for n in counts})
    return r.state is CORRIGIDA or r.state in (CORRIGIDA,) or counts[CORRIGIDA]


def harmless(r):
    return replace(r, correction=None, provision_id=None, warnings=())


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


def by_name(c):
    return Result(c, CitationState["CORRIGIDA"])


def by_members(c):
    return Result(c, CitationState.__members__["CORRIGIDA"])


def default(c, states):
    return Result(c, states.get(c, CORRIGIDA))


def correction(c):
    return Correction(c.span, "x", ErrorType.T3, "y")


def redirected(r):
    return replace(r, correction=other)


def moved(r):
    return dataclasses.replace(r, provision_id="y", citation=r.citation)
"""


def test_rn501_guard_names_a_new_builder_and_ignores_reads(tmp_path: Path) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado."

    Checks the guard itself on a synthetic module: each builder is named by line, and no read
    is."""
    (tmp_path / "rag").mkdir()
    (tmp_path / "rag" / "new.py").write_text(_OTHER_BUILDERS, encoding="utf-8")
    lines = _OTHER_BUILDERS.splitlines()
    members = 'CitationState.__members__["CORRIGIDA"]'
    expected = [
        f"rag/new.py:{lines.index(line) + 1} builds {what} in {function}, "
        "not an RN-402 step (RN-501)"
        for line, what, function in (
            ("    return replace(r, state=CitationState.CORRIGIDA)", STATE, "keyword"),
            ("    return Result(c, CORRIGIDA)", STATE, "positional"),
            ("        state = CitationState.CORRIGIDA", STATE, "Later.variable"),
            ('    return Result(c, CitationState("CORRIGIDA"))', STATE, "from_value"),
            ('    return Result(c, CitationState["CORRIGIDA"])', STATE, "by_name"),
            (f"    return Result(c, {members})", STATE, "by_members"),
            ("    return Result(c, states.get(c, CORRIGIDA))", STATE, "default"),
            ('    return Correction(c.span, "x", ErrorType.T3, "y")', "a Correction", "correction"),
            ("    return replace(r, correction=other)", "a replace of correction", "redirected"),
            (
                '    return dataclasses.replace(r, provision_id="y", citation=r.citation)',
                "a replace of provision_id, citation",
                "moved",
            ),
        )
    ]
    assert _unexpected(_scan(tmp_path)) == expected


# --- Behaviour over the evaluation set ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Corrected:
    case: Case
    gold: tuple[GoldCitation, ...]  # the gold labels of the result's span
    result: ValidationResult


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    """The whole evaluation set, read only."""
    return read_cases(CASES)


@pytest.fixture(scope="module")
def corrected(base_index: BaseIndex, cases: list[Case]) -> list[Corrected]:
    """Every CORRIGIDA of the whole evaluation set, with the gold labels of the same span."""
    validator = build_validator(base_index, FakeLookup(True), load_config())
    output = []
    for case in cases:
        gold: dict[tuple[int, int], list[GoldCitation]] = {}
        for g in case.citations:
            gold.setdefault((g.start, g.end), []).append(g)
        for r in validator.validate_text(case.text):
            if r.state is CitationState.CORRIGIDA:
                labels = tuple(gold.get((r.citation.start, r.citation.end), ()))
                output.append(Corrected(case, labels, r))
    return output


class Tree:
    """The base as the RN describes it, rebuilt from `parent_id` and `order` only, without the
    validator's index of the text."""

    def __init__(self, index: BaseIndex) -> None:
        self.provisions = index.provisions
        self.statutes = index.statutes
        self.listed = set(index.nonstandard_structure)
        self.blocks = [normalize_piece(b.text) for b in index.blocks]
        self.children: dict[str, list[str]] = {}
        for p in sorted(self.provisions.values(), key=lambda p: (p.statute_id, p.order)):
            if p.parent_id is not None:
                self.children.setdefault(p.parent_id, []).append(p.id)
        # RN-404: own text followed by the descendants', and where each child's is in it.
        self.full: dict[str, str] = {}
        self.spans: dict[str, list[tuple[int, int]]] = {}
        for id_ in self.provisions:
            self._build(id_)

    def _build(self, id_: str) -> str:
        if id_ not in self.full:
            text = normalize_piece(self.provisions[id_].text)
            self.spans[id_] = []
            for child in self.children.get(id_, []):
                part = self._build(child)
                start = len(text) + 1 if text else 0
                text = f"{text} {part}" if text and part else text or part
                self.spans[id_].append((start, start + len(part)))
            self.full[id_] = text
        return self.full[id_]

    def line(self, id_: str) -> list[str]:
        """The provision and its ancestors."""
        output = [id_]
        while (parent := self.provisions[output[-1]].parent_id) is not None:
            output.append(parent)
        return output

    def subtree(self, id_: str) -> list[str]:
        return [id_, *(d for c in self.children.get(id_, []) for d in self.subtree(c))]

    def in_force(self, id_: str) -> bool:
        return all(self.provisions[i].status is ProvisionStatus.IN_FORCE for i in self.line(id_))

    def repealed_statute(self, id_: str) -> bool:
        return self.statutes[self.provisions[id_].statute_id].repealed

    def raw_full(self, id_: str) -> str:
        """The full text without normalization, which the section 12 metric receives."""
        return " ".join(t for i in self.subtree(id_) if (t := self.provisions[i].text))

    def matching(self, quoted: str) -> set[str]:
        """RN-404, by brute force over every provision: those with an occurrence that is not
        inside a child's full text. An ancestor with an occurrence of its own counts (A2)."""
        found = set()
        for id_, text in self.full.items():
            if quoted not in text:
                continue
            for m in _word_matches(quoted, text):
                if not any(a <= m[0] and m[1] <= b for a, b in self.spans[id_]):
                    found.add(id_)
                    break
        return found


def _word_matches(quoted: str, text: str) -> list[tuple[int, int]]:
    """RN-404: the occurrences on word boundaries ("dez" is not in "dezoito"), overlaps too."""
    before = r"(?<!\w)" if re.match(r"\w", quoted) else ""
    after = r"(?!\w)" if re.match(r"\w", quoted[-1]) else ""
    pattern = f"(?={before}({re.escape(quoted)}){after})"
    return [m.span(1) for m in re.finditer(pattern, text)]


def _contains(text: str, quoted: str) -> bool:
    return bool(_word_matches(quoted, text))


# RN-305, as written: a paragraph with a Roman numeral, or a clause with an Arabic one.
_ROMAN_PARAGRAPH = re.compile(r"(?:§+|(?i:par[áa]grafo))\s*[IVXLCDM]+\b")
_ARABIC_CLAUSE = re.compile(r"\b(?i:incisos?|inc\.)\s*\d")


def _written_kind(span: str) -> str | None:
    """The level the span writes in an impossible way: "par", "inc" or None."""
    if _ROMAN_PARAGRAPH.search(span):
        return "par"
    return "inc" if _ARABIC_CLAUSE.search(span) else None


def _other_level_reading(cited: str, target: str, kind: str) -> bool:
    """RN-305: the same path, except that the segment written as `kind` is read at the other
    level, paragraph or clause."""
    written, read = cited.split("."), target.split(".")
    different = [(a, b) for a, b in zip(written, read, strict=False) if a != b]
    if len(written) != len(read) or len(different) != 1:
        return False
    a, b = (re.fullmatch(r"(par|inc)(\d+[A-Z]*)", segment) for segment in different[0])
    if a is None or b is None:
        return False
    return a[1] == kind and b[1] != kind and a[2] == b[2]


def _unique_reading(tree: Tree, cited: str, span: str) -> str | None:
    """RN-402, step 3a: the reading at the right level, if it exists and is unique."""
    kind = _written_kind(span)
    if kind is None:
        return None
    other = "inc" if kind == "par" else "par"
    readings = []
    segments = cited.split(".")
    for k, segment in enumerate(segments):
        if segment.startswith(kind):
            read = ".".join([*segments[:k], other + segment[len(kind) :], *segments[k + 1 :]])
            if read in tree.provisions:
                readings.append(read)
    parent, _, last = cited.rpartition(".")
    if last == "par1" and f"{parent}.parunico" in tree.provisions:
        return None  # "§ I" may be the sole paragraph
    return readings[0] if len(readings) == 1 else None


def _check_target_in_force(tree: Tree, target: str, where: str) -> None:
    """The correction's target is VIGENTE, with all its ancestors, in a statute not repealed.
    The strictest reading of "vigente" (A1, A2)."""
    why = f"{where}: RN ambiguity A1/A2 (what counts as vigente), strictest reading: {target}"
    assert tree.in_force(target), why
    assert not tree.repealed_statute(target), why


def _check_t7(tree: Tree, item: Corrected, cited: str, target: str, quoted: str, where: str) -> str:
    """RN-402, step 3a and the impossible hierarchy with both readings."""
    kind = _written_kind(item.result.citation.span)
    assert kind is not None, f"{where}: no impossible hierarchy in the span"
    assert _other_level_reading(cited, target, kind), f"{where}: {cited} read as {target}"
    assert target not in tree.listed, f"{where}: nonstandard structure {target}"
    if cited not in tree.provisions:
        if item.gold[0].quoted_text:  # even a short one
            assert quoted and _contains(tree.full[target], quoted), f"{where}: {target}"
            return "3a quoted"
        return "3a no quote"
    assert quoted, f"{where}: both readings exist and there is no quoted text"
    assert _contains(tree.full[target], quoted), f"{where}: {target}"
    assert not _contains(tree.full[cited], quoted), f"{where}: the quote also matches {cited}"
    return "two readings"


def _check_by_text(
    tree: Tree, item: Corrected, cited: str, target: str, quoted: str, where: str
) -> str:
    """RN-402, steps 3b and 5b: exactly one (RN-406), the locks and the order of the steps."""
    correction = item.result.correction
    assert correction is not None
    exists = cited in tree.provisions
    assert target != cited, where
    same_statute = tree.provisions[target].statute_id == cited.split(":")[0]
    assert same_statute == (correction.reason is ErrorType.T3), f"{where}: {target}"
    matching = tree.matching(quoted)
    if exists:  # 5b
        assert not _contains(tree.full[cited], quoted), f"{where}: step 5a comes first"
        assert tree.in_force(cited), f"{where}: step 4 comes first"
        assert cited not in tree.line(target), f"{where}: {target} descends from {cited}"
        matching -= set(tree.subtree(cited))
    else:  # 3b
        reading = _unique_reading(tree, cited, item.result.citation.span)
        assert reading is None or not _contains(tree.full[reading], quoted), (
            f"{where}: step 3a comes first, with {reading}"
        )
    # Provisions of repealed statutes count here: the strictest reading of "vigente" (A1).
    in_force = {i for i in matching if tree.in_force(i)}
    assert in_force == {target}, (
        f"{where}: not exactly one (RN-406; ambiguities A1, A2): {sorted(in_force)}, not {target}"
    )
    assert not any(_contains(b, quoted) for b in tree.blocks), f"{where}: amendment-block lock"
    locked = [i for i in tree.listed if i in tree.line(target) or target in tree.line(i)]
    assert not locked, f"{where}: nonstandard-structure lock, {locked}"
    return "5b" if exists else "3b"


def _check_t5(tree: Tree, item: Corrected, cited: str, target: str, quoted: str, where: str) -> str:
    """RN-402, step 5c, with the metric and the single-provision rule of section 12."""
    r, correction = item.result, item.result.correction
    assert correction is not None
    assert target == cited, f"{where}: {target}"
    assert correction.original == item.gold[0].quoted_text, where
    assert tree.in_force(cited), f"{where}: step 4 comes first"
    assert not _contains(tree.full[cited], quoted), f"{where}: step 5a comes first"
    ratio = similarity(item.gold[0].quoted_text or "", tree.raw_full(cited)).ratio
    assert ratio >= load_config().t5_similarity_threshold, f"{where}: similarity {ratio:.2f}"
    others = tree.matching(quoted)
    assert not others, (
        f"{where}: RN ambiguity A6 (what is another provision that matches), "
        f"strictest reading: {sorted(others)}"
    )
    assert any(correction.new in tree.provisions[i].text for i in tree.subtree(cited)), (
        f"{where}: the official excerpt is not whole in one provision"
    )
    amended = tree.provisions[cited].amended_by is not None
    assert (ErrorType.T6 in r.errors) == amended, where
    assert (ValidationWarning.REDACAO_ALTERADA in r.warnings) == amended, where
    return "5c"


def _check_facts(tree: Tree, item: Corrected) -> str:
    """The facts of the RN-402 step of one CORRIGIDA; returns the branch."""
    r, c = item.result, item.result.citation
    where = f"{item.case.id} {c.span!r} {r.errors}"
    t3, t4, t5, t7 = ErrorType.T3, ErrorType.T4, ErrorType.T5, ErrorType.T7
    assert len(r.errors) == len(set(r.errors)), where
    assert set(r.errors) in ({t7}, {t3}, {t4}, {t5}, {t5, ErrorType.T6}), where
    correction = r.correction
    assert correction is not None, where  # RN-502
    assert correction.reason in r.errors and correction.reason in (t3, t4, t5, t7), where
    assert correction.original and correction.new, where
    assert correction.original != correction.new, where
    assert item.case.text[c.start : c.end] == c.span, where
    target = correction.provision_id
    assert target in tree.provisions, where
    assert r.provision_id == target, where
    _check_target_in_force(tree, target, where)

    # The cited provision and the quoted text come from the gold label, not from the validator.
    assert len(item.gold) == 1, f"{where}: {len(item.gold)} gold labels in the span"
    gold = item.gold[0]
    assert gold.cited_provision is not None, where
    cited = canonical_id(gold.cited_provision)
    statute = tree.statutes.get(cited.split(":")[0])
    assert statute is not None and not statute.repealed, f"{where}: step 2 comes first"
    quoted = normalize_quoted(gold.quoted_text or "")
    if correction.reason is t7:
        return _check_t7(tree, item, cited, target, quoted, where)
    min_words = load_config().min_quoted_text_words
    assert len(quoted.split()) >= min_words, where  # RN-404: 3b, 5b and 5c
    check = _check_t5 if correction.reason is t5 else _check_by_text
    return check(tree, item, cited, target, quoted, where)


def test_rn501_every_corrigida_has_the_facts_of_its_rn402_step(
    base_index: BaseIndex, corrected: list[Corrected]
) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado."

    Checks, independently of the validator, that each CORRIGIDA of the evaluation set meets the
    conditions the RN writes for its step and for the steps before it."""
    tree = Tree(base_index)
    for item in corrected:
        _check_facts(tree, item)


def test_rn501_the_evaluation_set_exercises_every_corrigida_step(
    base_index: BaseIndex, cases: list[Case], corrected: list[Corrected]
) -> None:
    """RN-501: "Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado."

    Checks that the set produces every kind of correction in the gold labels, so the property
    above cannot pass on an empty or one-sided set."""
    kinds = {frozenset(item.result.errors) for item in corrected}
    gold = {
        frozenset(g.errors)
        for case in cases
        for g in case.citations
        if g.state is CitationState.CORRIGIDA
    }
    assert kinds == gold
    for error in (ErrorType.T3, ErrorType.T4, ErrorType.T5, ErrorType.T7):
        assert {error} in kinds
    assert {ErrorType.T5, ErrorType.T6} in kinds
    # T3 and T4 come from 3b (the cited provision does not exist) or 5b (it does).
    by_text = {
        canonical_id(g.cited_provision) in base_index.provisions
        for item in corrected
        for g in item.gold
        if g.cited_provision
        if set(item.result.errors) in ({ErrorType.T3}, {ErrorType.T4})
    }
    assert by_text == {False, True}, f"only one of 3b and 5b: {by_text}"
