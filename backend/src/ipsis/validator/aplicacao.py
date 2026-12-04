"""RN-505: the user's text changes only where a correction is marked (RN-502: the original is
kept in the result)."""

from dataclasses import dataclass

from ipsis.domain import EstadoCitacao, ResultadoValidacao, TipoErro
from ipsis.validator.explicacoes import Motivo
from ipsis.validator.outcomes import demote_correction


@dataclass(frozen=True, slots=True)
class TextoVerificado:
    """Result of the Verificar texto mode (RN-505)."""

    resultados: tuple[ResultadoValidacao, ...]
    texto_corrigido: str


def count_by_state(results: tuple[ResultadoValidacao, ...]) -> dict[EstadoCitacao, int]:
    """RN-607: citations per state, every state present (zero when absent)."""
    counts = dict.fromkeys(EstadoCitacao, 0)
    for r in results:
        counts[r.estado] += 1
    return counts


def _span(r: ResultadoValidacao) -> tuple[int, int] | None:
    """Where the correction goes: the quoted text for T5; the citation span for T3, T4 and T7."""
    c, correction = r.citacao, r.correcao
    assert correction is not None
    if correction.motivo is TipoErro.T5:
        if c.inicio_texto_citado is None or c.fim_texto_citado is None:
            return None
        return c.inicio_texto_citado, c.fim_texto_citado
    return c.inicio, c.fim


def aplicar_correcoes(
    texto: str, resultados: list[ResultadoValidacao], *, max_candidatos: int
) -> tuple[list[ResultadoValidacao], str]:
    """RN-505. Each correction replaces only its own span; the rest of the text stays the same.
    A correction whose original is not where expected, or that overlaps another, becomes
    DIVERGENTE (RN-503)."""
    spans: dict[int, tuple[int, int]] = {}
    unsafe: set[int] = set()
    for i, r in enumerate(resultados):
        if r.estado is not EstadoCitacao.CORRIGIDA or r.correcao is None:
            continue
        span = _span(r)
        if span is None or texto[span[0] : span[1]] != r.correcao.original:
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
        correction = output[i].correcao
        assert correction is not None
        corrected = corrected[:a] + correction.novo + corrected[b:]
    return output, corrected
