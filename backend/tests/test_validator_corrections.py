"""RN-502, RN-503 and RN-505: the corrections applied to the user's text.

Synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import (
    Citation,
    CitationState,
    CitationType,
    Correction,
    ErrorType,
    ExtractionMethod,
    ValidationResult,
)
from ipsis.validator.corrections import apply_corrections
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import F_ART1, F_ART2, _repo

C = CitationState


def _validator() -> Validator:
    return Validator(BaseIndex(_repo()), FakeLookup(None), Config())


def test_rn505_text_changes_only_at_the_corrections() -> None:
    start = "Primeiro,  o art. 1º do CC vale.\n"
    wrong = "art. 1º do CC"
    text = start + f"Depois, o {wrong} diz “{F_ART2}”.  Fim."
    v = _validator().check_text(text)
    states = [r.state for r in v.results]
    assert states == [C.CONFERIDA, C.CORRIGIDA]
    correction = v.results[1].correction
    assert correction is not None and correction.reason is ErrorType.T3
    expected = start + f"Depois, o {correction.new} diz “{F_ART2}”.  Fim."
    assert v.corrected_text == expected


def test_rn505_without_correction_the_text_does_not_change() -> None:
    text = "Veja o art. 1º do CC e o art. 99 do CC.\n\n  Nada mais."
    v = _validator().check_text(text)
    assert C.CORRIGIDA not in [r.state for r in v.results]
    assert v.corrected_text == text


def test_rn505_t5_replaces_only_the_text_between_quotes() -> None:
    words = F_ART1.split()
    changed_tree = " ".join(words[:5] + words[6:])  # one inner word removed
    text = f"O art. 1º do CC diz “{changed_tree}”, e segue."
    v = _validator().check_text(text)
    (r,) = v.results
    assert r.state is C.CORRIGIDA and r.correction is not None
    assert r.correction.reason is ErrorType.T5
    assert r.correction.original == changed_tree
    assert v.corrected_text == f"O art. 1º do CC diz “{r.correction.new}”, e segue."


def _corrected_result(start: int, end: int, text: str, new: str) -> ValidationResult:
    c = Citation(
        start,
        end,
        text[start:end],
        CitationType.SPECIFIC,
        "CC",
        "art. 1",
        None,
        ExtractionMethod.RULE,
    )
    return ValidationResult(
        c,
        C.CORRIGIDA,
        (ErrorType.T3,),
        provision_id="CC:art2",
        correction=Correction(c.span, new, ErrorType.T3, "CC:art2"),
    )


def test_rn503_overlapping_corrections_become_divergente() -> None:
    text = "abc art. 1 do CC def"
    a = _corrected_result(4, 16, text, "art. 2 do CC")
    b = _corrected_result(9, 16, text, "art. 2 do CC")
    results, corrected = apply_corrections(text, [a, b], max_candidates=3)
    assert [r.state for r in results] == [C.DIVERGENTE, C.DIVERGENTE]
    assert all(r.correction is None and r.candidates == ("CC:art2",) for r in results)
    new = write_id("CC:art2")
    assert all(r.explanation == explain(Reason.CORRECTION_NOT_APPLICABLE, new=new) for r in results)
    assert corrected == text


def test_rn503_original_not_matching_the_text_becomes_divergente() -> None:
    text = "abc art. 1 do CC def"
    r = _corrected_result(4, 16, text, "art. 2 do CC")
    r = r.__class__(
        r.citation,
        r.state,
        r.errors,
        provision_id=r.provision_id,
        correction=Correction("outra coisa", "art. 2 do CC", ErrorType.T3, "CC:art2"),
    )
    (output,), corrected = apply_corrections(text, [r], max_candidates=3)
    assert output.state is C.DIVERGENTE and corrected == text


def test_rn503_t5_without_quoted_text_position_becomes_divergente() -> None:
    text = "abc art. 1 do CC “frase” def"
    c = Citation(
        4, 16, "art. 1 do CC", CitationType.SPECIFIC, "CC", "art. 1", "frase", ExtractionMethod.RULE
    )
    r = ValidationResult(
        c,
        C.CORRIGIDA,
        (ErrorType.T5,),
        provision_id="CC:art1",
        correction=Correction("frase", "frase oficial", ErrorType.T5, "CC:art1"),
    )
    (output,), corrected = apply_corrections(text, [r], max_candidates=3)
    assert output.state is C.DIVERGENTE and corrected == text
