"""Result shapes the validator builds in more than one place."""

from dataclasses import replace

from ipsis.citations.writing import write_id
from ipsis.domain import Citation, CitationState, ValidationResult, ValidationWarning
from ipsis.validator.explanations import Motivo, explicar


def incomplete_out_of_base(citation: Citation, explanation: str) -> ValidationResult:
    """RN-402 (1c, statute not yet ingested, provision without a canonical ID, nonstandard
    structure): FORA_DA_BASE with the VERIFICACAO_INCOMPLETA warning."""
    return ValidationResult(
        citation,
        CitationState.FORA_DA_BASE,
        warnings=(ValidationWarning.VERIFICACAO_INCOMPLETA,),
        explanation=explanation,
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
    written out (`write_id`)."""
    if result.correction is None:  # kept under `python -O`; `validar` turns it into DIVERGENTE
        raise ValueError("demote_correction needs a CORRIGIDA")
    target = result.correction.provision_id
    return replace(
        result,
        state=CitationState.DIVERGENTE,
        provision_id=None,
        quoted_text_provision_id=None,
        correction=None,
        candidates=(target,)[:max_candidates],
        warnings=tuple(a for a in result.warnings if a is not ValidationWarning.ALTERACAO_RECENTE),
        explanation=explicar(reason, novo=write_id(target) if new is None else new),
    )
