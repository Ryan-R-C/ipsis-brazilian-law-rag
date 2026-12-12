"""RN-405 (search for the claim sentence among the candidates) and RN-201 in `validate_text`.

Synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

import logging
from collections.abc import Sequence

import pytest

from ipsis.citations.extraction import LLMCitation
from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import CitationState, ErrorType, ExtractionMethod
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import F_REPEATED, _repo

C = CitationState


class FakeSearch:
    def __init__(self, response: list[str], error: bool = False) -> None:
        self.response = response
        self.error = error
        self.requests: list[tuple[str, str]] = []

    def search(self, sentence: str, statute_id: str) -> list[str]:
        self.requests.append((sentence, statute_id))
        if self.error:
            raise RuntimeError("search unavailable")
        return self.response


class FakeExtractorLLM:
    def __init__(self, response: list[LLMCitation]) -> None:
        self.response = response
        self.spans: list[str] = []

    def extract(self, span: str) -> Sequence[LLMCitation]:
        self.spans.append(span)
        return self.response


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


def _validator(index: BaseIndex, search: FakeSearch | None) -> Validator:
    return Validator(index, FakeLookup(None), Config(), search=search)


def test_rn405_search_gets_the_sentence_without_the_citation_and_the_statute(
    index: BaseIndex,
) -> None:
    search = FakeSearch(["CC:art6"])
    text = "Antes. Segundo o art. 99 do CC, a coruja voa de noite. Depois."
    (r,) = _validator(index, search).validate_text(text)
    assert (r.state, r.errors) == (C.DIVERGENTE, (ErrorType.T2,))
    assert search.requests == [("Segundo o , a coruja voa de noite.", "CC")]


def test_rn405_claim_search_comes_before_the_neighbors(index: BaseIndex) -> None:
    without = _validator(index, None).validate_text("O art. 99 do CC diz algo.")[0]
    assert without.candidates == ("CC:art9", "CC:art8")
    with_ = _validator(index, FakeSearch(["CC:art6"])).validate_text("O art. 99 do CC diz algo.")
    assert with_[0].candidates == ("CC:art6", "CC:art9", "CC:art8")


def test_rn405_similarity_with_the_quoted_text_comes_before_the_search(index: BaseIndex) -> None:
    text = f"O art. 99 do CC diz “{F_REPEATED}”."
    (r,) = _validator(index, FakeSearch(["CC:art6"])).validate_text(text)
    assert r.state is C.DIVERGENTE
    assert r.candidates == ("CC:art3", "CC:art5", "CC:art6")


def test_rn405_search_stays_in_the_same_statute(index: BaseIndex) -> None:
    (r,) = _validator(index, FakeSearch(["CPC:art1", "CC:art6"])).validate_text(
        "O art. 99 do CC diz algo."
    )
    assert r.candidates == ("CC:art6", "CC:art9", "CC:art8")


def test_rn405_search_candidate_never_becomes_correction(index: BaseIndex) -> None:
    (r,) = _validator(index, FakeSearch(["CC:art1"])).validate_text("O art. 99 do CC diz algo.")
    assert (r.state, r.correction) == (C.DIVERGENTE, None)
    assert r.candidates[0] == "CC:art1"


def test_rn405_failing_search_only_drops_its_candidates(
    index: BaseIndex, caplog: pytest.LogCaptureFixture
) -> None:
    text = "O art. 99 do CC diz algo sigiloso."
    with caplog.at_level(logging.WARNING):
        (r,) = _validator(index, FakeSearch([], error=True)).validate_text(text)
    assert (r.state, r.candidates) == (C.DIVERGENTE, ("CC:art9", "CC:art8"))
    assert "sigiloso" not in caplog.text  # RN-701


def test_rn405_search_does_not_run_outside_divergente(index: BaseIndex) -> None:
    search = FakeSearch(["CC:art6"])
    (r,) = _validator(index, search).validate_text("O art. 1º do CC diz algo.")
    assert r.state is C.CONFERIDA and search.requests == []


def test_rn201_validate_text_uses_the_llm_extractor(index: BaseIndex) -> None:
    text = "Conforme o primeiro artigo do CC, vale a regra."
    span = "primeiro artigo do CC"
    llm = FakeExtractorLLM([LLMCitation(span, "CC", "art. 1", None)])
    v = _validator(index, None)
    assert [r.state for r in v.validate_text(text)] == [C.REFERENCIA_GENERICA]
    (r,) = v.validate_text(text, llm_extractor=llm)
    assert llm.spans == [text]
    assert r.citation.extraction_method is ExtractionMethod.LLM
    assert (r.state, r.provision_id) == (C.CONFERIDA, "CC:art1")
    assert v.check_text(text, llm_extractor=llm).results[0].state is C.CONFERIDA


# --- A citation extracted by the LLM never becomes CORRIGIDA (user decision, stage 7; RN-503) --


def test_rn503_llm_citation_that_would_be_corrected_becomes_divergente(index: BaseIndex) -> None:
    from tests.test_validator import F_ART2

    text = f"Conforme o primeiro artigo do CC, “{F_ART2}”."
    llm = FakeExtractorLLM([LLMCitation("primeiro artigo do CC", "CC", "art. 1", F_ART2)])
    v = _validator(index, None).check_text(text, llm_extractor=llm)
    (r,) = v.results
    assert (r.state, r.correction, r.provision_id) == (C.DIVERGENTE, None, None)
    assert r.errors == (ErrorType.T3,) and r.candidates == ("CC:art2",)
    assert "LLM" in r.explanation and len(r.explanation) <= 200
    assert r.explanation == explain(Reason.LLM_CORRECTION, new=write_id("CC:art2"))
    assert v.corrected_text == text


def test_rn503_llm_t5_does_not_correct_either(index: BaseIndex) -> None:
    from tests.test_validator import F_ART1

    words = F_ART1.split()
    changed_tree = " ".join(words[:5] + words[6:])
    text = f"Conforme o primeiro artigo do CC, “{changed_tree}”."
    llm = FakeExtractorLLM([LLMCitation("primeiro artigo do CC", "CC", "art. 1", changed_tree)])
    (r,) = _validator(index, None).validate_text(text, llm_extractor=llm)
    assert (r.state, r.correction) == (C.DIVERGENTE, None)
    assert ErrorType.T5 in r.errors and r.candidates == ("CC:art1",)


def test_rn503_the_same_citation_by_rule_stays_corrigida(index: BaseIndex) -> None:
    from tests.test_validator import F_ART2

    (r,) = _validator(index, None).validate_text(f"Conforme o art. 1º do CC, “{F_ART2}”.")
    assert r.state is C.CORRIGIDA
