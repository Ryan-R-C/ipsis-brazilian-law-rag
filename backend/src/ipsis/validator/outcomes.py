"""Result shapes the validator builds in more than one place."""

from dataclasses import replace

from ipsis.citations.escrita import escrever_id
from ipsis.domain import Citation, CitationState, ValidationResult, ValidationWarning
from ipsis.validator.explicacoes import Motivo, explicar


def incomplete_out_of_base(citation: Citation, explanation: str) -> ValidationResult:
    """RN-402 (1c, statute not yet ingested, provision without a canonical ID, nonstandard
    structure): FORA_DA_BASE with the VERIFICACAO_INCOMPLETA warning."""
    return ValidationResult(
        citation,
        CitationState.FORA_DA_BASE,
        avisos=(ValidationWarning.VERIFICACAO_INCOMPLETA,),
        explicacao=explanation,
    )


def demote_correction(
    result: ValidationResult,
    reason: Motivo,
    max_candidates: int,
    *,
    new: str | None = None,
) -> ValidationResult:
    """RN-503: a CORRIGIDA that cannot stand becomes DIVERGENTE. The error types stay, the
    correction target becomes the only candidate, ALTERACAO_RECENTE is dropped (it applies only
    to CONFERIDA and CORRIGIDA, RN-402 step 7) and the explanation says why there is no
    correction. `new` is the target as shown in the explanation; by default, the target's ID
    written out (`escrever_id`)."""
    if result.correcao is None:  # kept under `python -O`; `validar` turns it into DIVERGENTE
        raise ValueError("demote_correction needs a CORRIGIDA")
    target = result.correcao.dispositivo_id
    return replace(
        result,
        estado=CitationState.DIVERGENTE,
        dispositivo_id=None,
        dispositivo_trecho_id=None,
        correcao=None,
        candidatos=(target,)[:max_candidates],
        avisos=tuple(a for a in result.avisos if a is not ValidationWarning.ALTERACAO_RECENTE),
        explicacao=explicar(reason, novo=escrever_id(target) if new is None else new),
    )
