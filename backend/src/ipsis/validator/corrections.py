"""RN-505: the user's text changes only where a correction is marked (RN-502: the original is
kept in the result)."""

from dataclasses import dataclass

from ipsis.domain import CitationState, ErrorType, ValidationResult
from ipsis.validator.explanations import Motivo
from ipsis.validator.outcomes import demote_correction


@dataclass(frozen=True, slots=True)
class TextoVerificado:
    """Result of the Verificar texto mode (RN-505)."""

    resultados: tuple[ValidationResult, ...]
    texto_corrigido: str


def count_by_state(results: tuple[ValidationResult, ...]) -> dict[CitationState, int]:
    """RN-607: citations per state, every state present (zero when absent)."""
    counts = dict.fromkeys(CitationState, 0)
    for r in results:
        counts[r.state] += 1
    return counts


def _span(r: ValidationResult) -> tuple[int, int] | None:
    """Where the correction goes: the quoted text for T5; the citation span for T3, T4 and T7."""
    c, correction = r.citation, r.correction
    assert correction is not None
    if correction.reason is ErrorType.T5:
        if c.quoted_text_start is None or c.quoted_text_end is None:
            return None
        return c.quoted_text_start, c.quoted_text_end
    return c.start, c.end


def aplicar_correcoes(
    texto: str, resultados: list[ValidationResult], *, max_candidatos: int
) -> tuple[list[ValidationResult], str]:
    """RN-505. Each correction replaces only its own span; the rest of the text stays the same.
    A correction whose original is not where expected, or that overlaps another, becomes
    DIVERGENTE (RN-503)."""
    spans: dict[int, tuple[int, int]] = {}
    unsafe: set[int] = set()
    for i, r in enumerate(resultados):
        if r.state is not CitationState.CORRIGIDA or r.correction is None:
            continue
        span = _span(r)
        if span is None or texto[span[0] : span[1]] != r.correction.original:
            unsafe.add(i)
            continue
        spans[i] = span
    for i, (a, b) in spans.items():
        for j, (x, y) in spans.items():
            if i != j and a < y and x < b:
                unsafe.update((i, j))
    output = [
        demote_correction(r, Motivo.CORRECAO_NAO_APLICAVEL, max_candidatos) if i in unsafe else r
        for i, r in enumerate(resultados)
    ]
    corrected = texto
    safe = sorted(((span, i) for i, span in spans.items() if i not in unsafe), reverse=True)
    for (a, b), i in safe:
        correction = output[i].correction
        assert correction is not None
        corrected = corrected[:a] + correction.new + corrected[b:]
    return output, corrected
