"""RN-408: experimental T8 judge. The result goes only to `experimental_t8`; the state does not
change and none of it appears in the API (MVP).

Synthetic base from `test_validator` (made-up sentences, no law text, RN-806).
"""

from typing import Any

import pytest

from ipsis.api.schemas import CitationOut
from ipsis.config import Config
from ipsis.domain import CitationState
from ipsis.llm.judge import SCHEMA, LLMJudge
from ipsis.validator.index import BaseIndex
from ipsis.validator.t8 import apply_t8
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import F_ART1, _repo

C = CitationState
RIGHT = "O gato pula o muro, segundo o art. 1º do CC. Outra frase qualquer."
WITH_WRONG = "O gato pula o muro, segundo o art. 1º do CC. Já o art. 99 do CC diz outra coisa."


class FakeJudge:
    def __init__(self, veredito: str = "NAO_SUSTENTA", error: Exception | None = None) -> None:
        self.veredito = veredito
        self.error = error
        self.calls: list[tuple[str, str, str]] = []

    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]:
        self.calls.append((claim, provision_id, official_text))
        if self.error is not None:
            raise self.error
        return {"veredito": self.veredito, "justificativa": "j"}


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


def _verify(index: BaseIndex, text: str, judge: FakeJudge, *, enabled: bool = True) -> Any:
    config = Config(t8_experimental=enabled)
    v = Validator(index, FakeLookup(None), config).check_text(text)
    return v, apply_t8(text, v, index, judge, config)


def test_rn408_off_does_not_call_the_judge(index: BaseIndex) -> None:
    judge = FakeJudge()
    before, after = _verify(index, RIGHT, judge, enabled=False)
    assert judge.calls == []
    assert after == before
    assert all(r.experimental_t8 is None for r in after.results)


def test_rn408_judge_does_not_change_state(index: BaseIndex) -> None:
    before, after = _verify(index, RIGHT, FakeJudge("NAO_SUSTENTA"))
    [a], [d] = before.results, after.results
    assert d.state is C.CONFERIDA
    assert d.experimental_t8 == {"veredito": "NAO_SUSTENTA", "justificativa": "j"}
    # Everything else stays the same: state, errors, explanation and corrected text.
    assert d.state == a.state and d.errors == a.errors and d.explanation == a.explanation
    assert after.corrected_text == before.corrected_text


def test_rn408_only_conferidas_go_to_the_judge(index: BaseIndex) -> None:
    judge = FakeJudge()
    _, after = _verify(index, WITH_WRONG, judge)
    states = [r.state for r in after.results]
    assert C.CONFERIDA in states and len(states) == 2
    assert [d for _, d, _ in judge.calls] == ["CC:art1"]
    for r in after.results:
        assert (r.experimental_t8 is not None) == (r.state is C.CONFERIDA)


def test_rn408_judge_gets_sentence_without_citation_and_base_text(index: BaseIndex) -> None:
    judge = FakeJudge()
    _verify(index, RIGHT, judge)
    [(afirmacao, dispositivo, official)] = judge.calls
    assert "art. 1º" not in afirmacao and "gato pula o muro" in afirmacao
    assert dispositivo == "CC:art1"
    assert official == index.full_text("CC:art1")
    assert F_ART1 in official


def test_rn408_judge_failure_does_not_block(index: BaseIndex) -> None:
    _, after = _verify(index, RIGHT, FakeJudge(error=RuntimeError("x")))
    [d] = after.results
    assert d.state is C.CONFERIDA
    assert d.experimental_t8 == {"veredito": None, "falha": "RuntimeError"}


def test_rn408_api_does_not_expose_experimental_t8() -> None:
    assert not any("t8" in name for name in CitationOut.model_fields)


class _JsonModel:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.requests: list[tuple[str, str, dict[str, Any]]] = []

    def generate(self, *_: Any) -> Any:
        raise AssertionError("unused")

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        self.requests.append((system, text, schema))
        return self.response


def test_rn408_llm_judge_returns_verdict() -> None:
    model = _JsonModel({"veredito": "SUSTENTA", "justificativa": "ok"})
    output = LLMJudge(model).judge("afirmação", "CC:art1", "texto oficial")
    assert output == {"veredito": "SUSTENTA", "justificativa": "ok"}
    [(_, text, schema)] = model.requests
    assert "afirmação" in text and "texto oficial" in text and "art. 1º do CC" in text
    assert schema is SCHEMA


@pytest.mark.parametrize(
    "response",
    [{"veredito": "TALVEZ", "justificativa": "x"}, {"veredito": "SUSTENTA"}, "SUSTENTA"],
)
def test_rn408_llm_judge_refuses_invalid_format(response: Any) -> None:
    with pytest.raises(ValueError):
        LLMJudge(_JsonModel(response)).judge("a", "CC:art1", "t")


def test_rn408_without_claim_does_not_call_the_judge(index: BaseIndex) -> None:
    judge = FakeJudge()
    _, after = _verify(index, "Art. 1º do CC.", judge)
    assert judge.calls == []
    assert all(r.experimental_t8 is None for r in after.results)
