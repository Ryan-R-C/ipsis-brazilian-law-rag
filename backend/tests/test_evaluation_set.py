"""Versioned test set (RN-801, RN-802, RN-806), checked against the base."""

import re
import unicodedata
from dataclasses import replace
from pathlib import Path

import pytest

from evaluation.composition import composition_problems, label_problems
from evaluation.generator.__main__ import CASES_FILE, generate
from evaluation.generator.passages import GeneratorIndex, strong_normalize
from evaluation.generator.transformations import MIN_GENERATED_QUOTE_WORDS, STATUTE_NUMBERS
from evaluation.model import (
    NONEXISTENT,
    Case,
    CaseSource,
    GoldCitation,
    Transformation,
    read_cases,
    serialize,
)
from ipsis.base.files import read_amendment_blocks, read_statutes
from ipsis.config import load_config
from ipsis.domain import CitationState, ErrorType, ProvisionStatus
from ipsis.validator.index import BaseIndex

from .conftest import BASE_DIR

REPEATED = (Transformation.CORRECT_REPEATED_QUOTE, Transformation.TRAP_AMBIGUOUS)


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return read_cases(CASES_FILE)


@pytest.fixture(scope="module")
def index() -> GeneratorIndex:
    return GeneratorIndex.load(BASE_DIR)


def test_rn801_every_case_has_a_complete_gold_label(cases: list[Case]) -> None:
    assert [p for c in cases for p in label_problems(c)] == []
    assert len({c.id for c in cases}) == len(cases)


def test_rn802_minimum_composition_and_at_least_as_many_correct(cases: list[Case]) -> None:
    assert composition_problems(cases, load_config().min_cases_per_type) == []


def test_rn801_correct_provision_exists_in_the_base(
    cases: list[Case], index: GeneratorIndex
) -> None:
    for case in cases:
        (c,) = case.citations
        if c.correct_provision not in (None, NONEXISTENT):
            assert c.correct_provision in index.provisions, case.id


def test_rn501_correction_target_is_in_force(cases: list[Case], index: GeneratorIndex) -> None:
    for case in cases:
        (c,) = case.citations
        if c.state in (CitationState.CORRIGIDA, CitationState.CONFERIDA):
            assert index.in_force_with_ancestors(c.correct_provision or ""), case.id


def test_rn803_t6_cites_provision_not_in_force(cases: list[Case], index: GeneratorIndex) -> None:
    for case in cases:
        if case.transformation is Transformation.T6:
            (c,) = case.citations
            status = index.provisions[c.correct_provision or ""].status
            assert status is not ProvisionStatus.IN_FORCE, case.id


def test_rn806_case_spans_come_from_the_base(cases: list[Case], index: GeneratorIndex) -> None:
    """Unchanged quoted span: appears only once in the base, in the text of the source provision.
    Changed span (T5): appears nowhere in the base."""
    for case in cases:
        (c,) = case.citations
        if c.quoted_text is None:
            continue
        strong = strong_normalize(c.quoted_text)
        t = case.transformation
        if t in (Transformation.T5_LIGHT, Transformation.T5_HEAVY):
            assert not index.occurs(strong), case.id
        elif t in REPEATED:
            assert index.occurs(strong) and not index.in_block_strong(strong), case.id
        elif t is Transformation.TRAP_BLOCK:
            assert index.unique_among_provisions(strong, case.origin or ""), case.id
            assert index.in_block_strong(strong), case.id
        else:
            assert index.unique_in(strong, case.origin or ""), case.id


def test_rn803_t1_and_fora_da_base_have_lexml_proof(cases: list[Case]) -> None:
    expected = {Transformation.T1: False, Transformation.FORA_DA_BASE: True}
    for case in cases:
        if case.transformation in expected:
            assert case.evidence is not None, case.id
            assert case.evidence["existe"] is expected[case.transformation], case.id
            assert case.evidence["url"].startswith("https://www.lexml.gov.br/urn/"), case.id


def test_rn806_set_reproducible_from_the_base(cases: list[Case]) -> None:
    """Regenerating offline, with the stored LexML queries, gives the same file."""
    by_type = sum(1 for c in cases if c.transformation is Transformation.T2)
    regenerated, _, _ = generate(by_type, offline=True)
    assert serialize(regenerated) == Path(CASES_FILE).read_text(encoding="utf-8")


def test_rn404_generated_span_respects_minimum_words(cases: list[Case]) -> None:
    """If MIN_PALAVRAS_TEXTO_CITADO rose above the span length, T3/T4 would stop correcting."""
    minimum = load_config().min_quoted_text_words
    assert minimum <= MIN_GENERATED_QUOTE_WORDS
    for case in cases:
        if case.transformation in (Transformation.T3, Transformation.T4, Transformation.CORRECT):
            (c,) = case.citations
            if c.quoted_text is not None:
                assert len(c.quoted_text.split()) >= MIN_GENERATED_QUOTE_WORDS, case.id
        if case.transformation is Transformation.TRAP_SHORT:
            (c,) = case.citations
            assert len((c.quoted_text or "").split()) < minimum, case.id


def test_rn402_cited_targets_consistent_with_the_label(
    cases: list[Case], index: GeneratorIndex
) -> None:
    """T2: the cited one does not exist. T3/T4: the cited one does not exist (3b) or is in force on
    its own line (5b). T7: the wrong reading does not exist (3a)."""
    last = {d: index.last_article_number(d) for d in index.statutes}
    for case in cases:
        (c,) = case.citations
        cited = c.cited_provision
        if case.transformation in (Transformation.T2, Transformation.TRAP_SHORT):
            assert cited and cited not in index.provisions, case.id
            statute, path = cited.split(":", 1)
            assert int(re.match(r"art(\d+)", path)[1]) > last[statute], case.id  # type: ignore[index]
        elif case.transformation is Transformation.TRAP_AMBIGUOUS:
            assert cited, case.id
            if cited in index.provisions:
                assert index.in_force_with_ancestors(cited) and c.correct_provision == cited, (
                    case.id
                )
                assert c.errors == (ErrorType.T5,), case.id
            else:
                assert (c.correct_provision, c.errors) == (NONEXISTENT, (ErrorType.T2,)), case.id
        elif case.transformation in (
            Transformation.T3,
            Transformation.T4,
            Transformation.T7,
            Transformation.TRAP_BLOCK,
        ):
            assert cited and cited != c.correct_provision, case.id
            if case.transformation is Transformation.T7:
                assert cited not in index.provisions, case.id
            elif cited in index.provisions:
                assert index.in_force_with_ancestors(cited), case.id


def test_rn103_excluded_numbers_include_the_base_ones() -> None:
    numbers = {d.number for d in read_statutes(BASE_DIR) if d.number is not None}
    assert numbers <= STATUTE_NUMBERS


def _rn404(text: str) -> str:
    """RN-404 normalization, independent of the generator (without removing inner punctuation)."""
    t = unicodedata.normalize("NFC", text).lower()
    t = re.sub(r"[“”«»\"]", '"', t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[–—]", "-", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(".,;:!?").strip()


def test_rn404_unique_span_by_the_rn_normalization(
    cases: list[Case], index: GeneratorIndex
) -> None:
    """Independent check: by the full text (RN-404), the deepest provision containing the span is
    only the source one, and no amendment block contains it (RN-402 v1.4)."""
    raw: dict[str, str] = {}

    def build(id_: str) -> str:
        if id_ not in raw:
            parts = [index.provisions[id_].text]
            parts += [build(f) for f in index.children.get(id_, [])]
            raw[id_] = " ".join(parts)
        return raw[id_]

    full = {id_: _rn404(build(id_)) for id_ in index.provisions}
    blocks = [
        _rn404(b.text)
        for d in read_statutes(BASE_DIR)
        for b in read_amendment_blocks(BASE_DIR, d.id)
    ]
    for case in cases:
        (c,) = case.citations
        if c.quoted_text is None:
            continue
        q = _rn404(c.quoted_text)
        contains = {i for i, t in full.items() if q in t}
        t = case.transformation
        if t in (Transformation.T5_LIGHT, Transformation.T5_HEAVY):
            assert not contains, case.id
            continue
        deep = {i for i in contains if not any(f in contains for f in index.children.get(i, []))}
        in_block = any(q in b for b in blocks)
        if t in REPEATED:
            in_force_ids = {i for i in deep if index.in_force_with_ancestors(i)}
            assert len(in_force_ids) >= 2 and not in_block, case.id  # RN-406
            # 5a: the span is in the cited provision (correct) or it is not (trap).
            inside = c.cited_provision in contains
            assert inside is (t is Transformation.CORRECT_REPEATED_QUOTE), case.id
        else:
            assert deep == {case.origin}, case.id
            assert in_block is (t is Transformation.TRAP_BLOCK), case.id


# Made-up words only (RN-806): label_problems never reads the base.
SPAN = "zorbo do blimpo"
QUOTE = "o quaxo verde flutua sobre a mimba"
TEXT = f"Segundo o {SPAN}, “{QUOTE}”."


@pytest.fixture(scope="module")
def provision_id(base_index: BaseIndex) -> str:
    return next(iter(base_index.provisions))


def _gold(provision: str | None, **changes: object) -> GoldCitation:
    """A valid CONFERIDA label over SPAN, with the given fields changed."""
    valid = GoldCitation(
        start=TEXT.index(SPAN),
        end=TEXT.index(SPAN) + len(SPAN),
        span=SPAN,
        quoted_text=QUOTE,
        correct_provision=provision,
        state=CitationState.CONFERIDA,
    )
    return replace(valid, **changes)  # type: ignore[arg-type]


def _case(*citations: GoldCitation) -> Case:
    return Case(id="zorbo-1", source=CaseSource.INJECTED, text=TEXT, citations=citations)


def test_rn801_valid_labels_report_nothing(provision_id: str) -> None:
    case = _case(
        _gold(provision_id),
        _gold(provision_id, state=CitationState.CORRIGIDA, errors=(ErrorType.T3,)),
        _gold(NONEXISTENT, state=CitationState.DIVERGENTE, errors=(ErrorType.T2,)),
        _gold(None, state=CitationState.FORA_DA_BASE, quoted_text=None),
    )
    assert label_problems(case) == []


def test_rn801_case_without_citation_is_reported() -> None:
    """A convention of the test-set format (`evaluation/model.py`), not a rule written in RN-801
    or RN-802: every case carries at least one citation."""
    assert label_problems(_case()) == ["zorbo-1: no citation"]


def test_rn801_position_not_matching_the_span_is_reported(provision_id: str) -> None:
    case = _case(_gold(provision_id, start=TEXT.index(SPAN) + 1))
    assert label_problems(case) == ["zorbo-1: position does not match the span"]


def test_rn801_conferida_with_errors_is_reported(provision_id: str) -> None:
    case = _case(_gold(provision_id, errors=(ErrorType.T5,)))
    assert label_problems(case) == ["zorbo-1: CONFERIDA with errors"]


@pytest.mark.parametrize("state", [CitationState.CORRIGIDA, CitationState.DIVERGENTE])
def test_rn801_wrong_state_without_error_type_is_reported(
    state: CitationState, provision_id: str
) -> None:
    case = _case(_gold(provision_id, state=state))
    assert label_problems(case) == [f"zorbo-1: {state.value} without an error type"]


def test_rn801_rn407_fora_da_base_with_an_error_is_reported() -> None:
    case = _case(_gold(None, state=CitationState.FORA_DA_BASE, errors=(ErrorType.T1,)))
    assert label_problems(case) == ["zorbo-1: FORA_DA_BASE with an error or a provision"]


@pytest.mark.parametrize("target", ["from the base", NONEXISTENT])
def test_rn801_fora_da_base_with_a_provision_is_reported(target: str, provision_id: str) -> None:
    """The error half follows RN-407 and RN-402 (FORA_DA_BASE never carries an error type). The
    provision half is a convention of `evaluation/model.py` (FORA_DA_BASE has no correct
    provision), not a rule written in RN-801."""
    provision = provision_id if target == "from the base" else target
    case = _case(_gold(provision, state=CitationState.FORA_DA_BASE))
    assert label_problems(case) == ["zorbo-1: FORA_DA_BASE with an error or a provision"]


@pytest.mark.parametrize("missing", [None, ""])
def test_rn801_missing_correct_provision_is_reported(missing: str | None) -> None:
    assert label_problems(_case(_gold(missing))) == ["zorbo-1: no correct provision"]


def test_rn801_corrigida_to_a_nonexistent_provision_is_reported() -> None:
    case = _case(_gold(NONEXISTENT, state=CitationState.CORRIGIDA, errors=(ErrorType.T3,)))
    assert label_problems(case) == ["zorbo-1: CORRIGIDA to a nonexistent provision"]


@pytest.mark.parametrize(
    "quoted", ["o plonco azul afunda sob a mimba", f"{QUOTE} depois"], ids=["absent", "partial"]
)
def test_rn801_quoted_text_outside_the_paragraph_is_reported(
    quoted: str, provision_id: str
) -> None:
    case = _case(_gold(provision_id, quoted_text=quoted))
    assert label_problems(case) == ["zorbo-1: quoted text outside the paragraph"]


# --- Surviving mutants of RN-8xx ---

MINIMUM = 3
# RN-802: "Cada tipo de T1 a T7 e T9". Written out here, so the test does not read the list from
# the code it checks.
TYPES_WITH_A_MINIMUM = tuple(ErrorType(f"T{n}") for n in (1, 2, 3, 4, 5, 6, 7, 9))


def _composition(wrong_by_type: dict[ErrorType, int], correct: int) -> list[Case]:
    """Made-up labels only: composition reads nothing but the error types (RN-806)."""
    wrong = [
        _gold(NONEXISTENT, state=CitationState.DIVERGENTE, errors=(t,))
        for t, n in wrong_by_type.items()
        for _ in range(n)
    ]
    return [_case(c) for c in [*wrong, *[_gold("zorbo")] * correct]]


def test_rn802_composition_at_both_limits_reports_nothing() -> None:
    """RN-802: "pelo menos `MIN_CASOS_POR_TIPO` casos" and "pelo menos tantas citações corretas
    quanto erradas": the exact minimum and an exact tie are enough."""
    wrong = dict.fromkeys(TYPES_WITH_A_MINIMUM, MINIMUM)
    assert composition_problems(_composition(wrong, sum(wrong.values())), MINIMUM) == []


@pytest.mark.parametrize("short", TYPES_WITH_A_MINIMUM)
def test_rn802_each_type_one_case_below_the_minimum_is_reported(short: ErrorType) -> None:
    """RN-802: "Cada tipo de T1 a T7 e T9 tem pelo menos `MIN_CASOS_POR_TIPO` casos"."""
    wrong = dict.fromkeys(TYPES_WITH_A_MINIMUM, MINIMUM) | {short: MINIMUM - 1}
    problems = composition_problems(_composition(wrong, sum(wrong.values())), MINIMUM)
    assert problems == [f"{short}: {MINIMUM - 1} cases (minimum {MINIMUM})"]


def test_rn802_one_correct_citation_fewer_than_the_wrong_ones_is_reported() -> None:
    """RN-802: "há pelo menos tantas citações corretas quanto erradas (para medir correção
    indevida)"."""
    wrong = dict.fromkeys(TYPES_WITH_A_MINIMUM, MINIMUM)
    total = sum(wrong.values())
    problems = composition_problems(_composition(wrong, total - 1), MINIMUM)
    assert problems == [f"correct ({total - 1}) < wrong ({total})"]
