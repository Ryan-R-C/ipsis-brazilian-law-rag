"""Composition of the test set (RN-802)."""

from collections import Counter

from evaluation.model import NONEXISTENT, Case
from ipsis.domain import CitationState, ErrorType

# RN-802: types with a minimum number of cases (T8 is labeled only by hand and stays out).
REQUIRED_TYPES = tuple(t for t in ErrorType if t is not ErrorType.T8)


def count_by_type(cases: list[Case]) -> Counter[ErrorType]:
    """Citations with each error type in the gold label."""
    return Counter(e for case in cases for c in case.citations for e in c.errors)


def composition_problems(cases: list[Case], min_cases_per_type: int) -> list[str]:
    """RN-802: each type from T1 to T7 and T9 with the minimum of cases, and correct >= wrong."""
    problems = []
    by_type = count_by_type(cases)
    for error_type in REQUIRED_TYPES:
        if by_type[error_type] < min_cases_per_type:
            problems.append(
                f"{error_type}: {by_type[error_type]} cases (minimum {min_cases_per_type})"
            )
    citations = [c for case in cases for c in case.citations]
    correct = sum(1 for c in citations if not c.errors)
    wrong = len(citations) - correct
    if correct < wrong:
        problems.append(f"correct ({correct}) < wrong ({wrong})")
    return problems


def label_problems(case: Case) -> list[str]:
    """RN-801: every label has a state consistent with its errors and correct provision."""
    problems = []
    if not case.citations:
        problems.append(f"{case.id}: no citation")
    for c in case.citations:
        if case.text[c.start : c.end] != c.span:
            problems.append(f"{case.id}: position does not match the span")
        if c.state is CitationState.CONFERIDA and c.errors:
            problems.append(f"{case.id}: CONFERIDA with errors")
        if c.state in (CitationState.CORRIGIDA, CitationState.DIVERGENTE) and not c.errors:
            problems.append(f"{case.id}: {c.state} without an error type")
        if c.state is CitationState.FORA_DA_BASE:
            if c.errors or c.correct_provision is not None:
                problems.append(f"{case.id}: FORA_DA_BASE with an error or a provision")
        elif not c.correct_provision:
            problems.append(f"{case.id}: no correct provision")
        if c.state is CitationState.CORRIGIDA and c.correct_provision == NONEXISTENT:
            problems.append(f"{case.id}: CORRIGIDA to a nonexistent provision")
        if c.quoted_text is not None and f"“{c.quoted_text}”" not in case.text:
            problems.append(f"{case.id}: quoted text outside the paragraph")
    return problems
