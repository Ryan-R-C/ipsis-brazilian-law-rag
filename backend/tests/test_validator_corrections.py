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
from tests.test_validator import F_ART1, F_ART2, F_ART2_PAR1, F_OTHER, _repo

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


def test_rn505_several_corrections_in_one_text_change_only_their_spans() -> None:
    """RN-505 with three corrections of different lengths in one text: the user's text only
    changes at their spans, so the splicing must not drift."""
    words = F_ART1.split()
    altered = " ".join(words[:5] + words[6:])  # one inner word removed
    # Each citation sits in its own sentence: quotes between two citations of one sentence
    # have no owner (RN-206, decision recorded in docs/memoria/etapa-4.md).
    head, after_t3 = "Primeiro,  o ", " diz “"
    between_t3_t5, after_t5_cit = "”.\n\n  Depois, o ", " diz “"
    between_t5_t4, after_t4 = "”. Já o ", f" diz “{F_OTHER}”.  Fim.\n"
    wrong_t3, cit_t5, wrong_t4 = "art. 99 do CC", "art. 1º do CC", "artigo 98 do CC"
    text = (
        head + wrong_t3 + after_t3 + F_ART2_PAR1
        + between_t3_t5 + cit_t5 + after_t5_cit + altered
        + between_t5_t4 + wrong_t4 + after_t4
    )  # fmt: skip

    v = _validator().check_text(text)

    assert [(r.state, r.errors) for r in v.results] == [
        (C.CORRIGIDA, (ErrorType.T3,)),
        (C.CORRIGIDA, (ErrorType.T5,)),
        (C.CORRIGIDA, (ErrorType.T4,)),
    ]
    t3, t5, t4 = (r.correction for r in v.results)
    assert t3 is not None and t5 is not None and t4 is not None
    new_t3, new_t4 = write_id("CC:art2.par1"), write_id("CPC:art1")
    assert (t3.new, t4.new) == (new_t3, new_t4)
    assert t5.new == F_ART1
    # RN-502: each correction names its reason and the provision it points to.
    assert [(c.reason, c.provision_id) for c in (t3, t5, t4)] == [
        (ErrorType.T3, "CC:art2.par1"),
        (ErrorType.T5, "CC:art1"),
        (ErrorType.T4, "CPC:art1"),
    ]
    # Precondition of the data, not a rule: T5 rewrites the quote and T3 and T4 the label, and
    # the replacements grow and shrink, so a splice that ignored the offsets would drift.
    assert len(new_t3) > len(wrong_t3) and len(F_ART1) > len(altered)
    assert len(new_t4) < len(wrong_t4)
    # Each original is the exact text at its citation's span (the label, or the quote for T5).
    r3, r5, r4 = (r.citation for r in v.results)
    assert t3.original == text[r3.start : r3.end] == wrong_t3
    assert r5.quoted_text_start is not None and r5.quoted_text_end is not None
    assert t5.original == text[r5.quoted_text_start : r5.quoted_text_end] == altered
    assert t4.original == text[r4.start : r4.end] == wrong_t4
    assert v.corrected_text == (
        head + new_t3 + after_t3 + F_ART2_PAR1
        + between_t3_t5 + cit_t5 + after_t5_cit + F_ART1
        + between_t5_t4 + new_t4 + after_t4
    )  # fmt: skip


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


# --- Surviving mutants of RN-5xx/RN-6xx ---------------------------------------------------------


def test_rn503_rn505_two_corrections_of_the_same_span_become_divergente() -> None:
    """RN-503: "empate (...) resulta em DIVERGENTE". RN-505: "o texto do usuário só muda nas
    correções marcadas": two replacements of one span cannot both be applied. Built by hand, as
    in the overlapping test above: real extraction does not reach it today (list items get no
    quoted text, and shared spans are demoted earlier), so this guards `apply_corrections`."""
    text = "abc art. 1 do CC def"
    a = _corrected_result(4, 16, text, "art. 2 do CC")
    b = _corrected_result(4, 16, text, "art. 3 do CC")
    results, corrected = apply_corrections(text, [a, b], max_candidates=3)
    assert [(r.state, r.correction) for r in results] == [(C.DIVERGENTE, None)] * 2
    assert corrected == text
