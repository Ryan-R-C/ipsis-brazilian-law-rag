"""RN-402 and RN-503: the result shapes shared by the validator steps.

Synthetic citation (no law text, RN-806); the provision IDs are placeholders.
"""

from ipsis.citations.writing import write_id
from ipsis.domain import (
    Citation,
    CitationState,
    CitationType,
    Correction,
    ErrorType,
    ExtractionMethod,
    ValidationResult,
    ValidationWarning,
)
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.outcomes import demote_correction, incomplete_out_of_base

CITATION = Citation(
    0, 13, "art. 1º do CC", CitationType.SPECIFIC, "CC", "art. 1º", None, ExtractionMethod.RULE
)
TARGET = "CC:art2"


def _corrected() -> ValidationResult:
    return ValidationResult(
        CITATION,
        CitationState.CORRIGIDA,
        (ErrorType.T3,),
        provision_id=TARGET,
        quoted_text_provision_id=TARGET,
        correction=Correction(CITATION.span, "novo escrito", ErrorType.T3, TARGET),
        warnings=(ValidationWarning.REDACAO_ALTERADA, ValidationWarning.ALTERACAO_RECENTE),
        explanation="antes",
    )


def test_rn402_incomplete_out_of_base_has_the_warning() -> None:
    r = incomplete_out_of_base(CITATION, "x")
    assert r.state is CitationState.FORA_DA_BASE
    assert r.warnings == (ValidationWarning.VERIFICACAO_INCOMPLETA,)
    assert (r.errors, r.provision_id, r.correction, r.candidates) == ((), None, None, ())
    assert r.explanation == "x"


def test_rn503_demoted_correction_keeps_errors_and_targets_the_candidate() -> None:
    r = demote_correction(_corrected(), Reason.CORRECTION_NOT_APPLICABLE, 3)
    assert r.state is CitationState.DIVERGENTE
    assert r.errors == (ErrorType.T3,)
    assert (r.provision_id, r.quoted_text_provision_id, r.correction) == (None, None, None)
    assert r.candidates == (TARGET,)
    assert r.warnings == (
        ValidationWarning.REDACAO_ALTERADA,
    )  # ALTERACAO_RECENTE only on CONFERIDA/CORRIGIDA
    assert r.explanation == explain(Reason.CORRECTION_NOT_APPLICABLE, new=write_id(TARGET))


def test_rn503_demoted_correction_uses_the_given_new_text_and_candidate_limit() -> None:
    r = demote_correction(_corrected(), Reason.CORRECTION_IN_LIST, 0, new="novo escrito")
    assert r.candidates == ()
    assert r.explanation == explain(Reason.CORRECTION_IN_LIST, new="novo escrito")
