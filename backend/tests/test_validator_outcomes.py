"""RN-402 and RN-503: the result shapes shared by the validator steps.

Synthetic citation (no law text, RN-806); the provision IDs are placeholders.
"""

from ipsis.citations.escrita import escrever_id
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
from ipsis.validator.explicacoes import Motivo, explicar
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
        dispositivo_id=TARGET,
        dispositivo_trecho_id=TARGET,
        correcao=Correction(CITATION.trecho, "novo escrito", ErrorType.T3, TARGET),
        avisos=(ValidationWarning.REDACAO_ALTERADA, ValidationWarning.ALTERACAO_RECENTE),
        explicacao="antes",
    )


def test_rn402_incomplete_out_of_base_has_the_warning() -> None:
    r = incomplete_out_of_base(CITATION, "x")
    assert r.estado is CitationState.FORA_DA_BASE
    assert r.avisos == (ValidationWarning.VERIFICACAO_INCOMPLETA,)
    assert (r.erros, r.dispositivo_id, r.correcao, r.candidatos) == ((), None, None, ())
    assert r.explicacao == "x"


def test_rn503_demoted_correction_keeps_errors_and_targets_the_candidate() -> None:
    r = demote_correction(_corrected(), Motivo.CORRECAO_NAO_APLICAVEL, 3)
    assert r.estado is CitationState.DIVERGENTE
    assert r.erros == (ErrorType.T3,)
    assert (r.dispositivo_id, r.dispositivo_trecho_id, r.correcao) == (None, None, None)
    assert r.candidatos == (TARGET,)
    assert r.avisos == (
        ValidationWarning.REDACAO_ALTERADA,
    )  # ALTERACAO_RECENTE only on CONFERIDA/CORRIGIDA
    assert r.explicacao == explicar(Motivo.CORRECAO_NAO_APLICAVEL, novo=escrever_id(TARGET))


def test_rn503_demoted_correction_uses_the_given_new_text_and_candidate_limit() -> None:
    r = demote_correction(_corrected(), Motivo.CORRECAO_EM_LISTA, 0, new="novo escrito")
    assert r.candidatos == ()
    assert r.explicacao == explicar(Motivo.CORRECAO_EM_LISTA, novo="novo escrito")
