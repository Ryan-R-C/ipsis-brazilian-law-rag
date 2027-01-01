"""Ask mode: generation, CONFERINDO (RN-606) and regeneration (RN-504).

The LLM is fake and returns scripted answers. Synthetic base from `test_validator` (made-up
sentences, no law text, RN-806).
"""

import logging
from collections.abc import Iterator, Sequence
from typing import Any

import pytest

from ipsis.config import Config
from ipsis.domain import CitationState
from ipsis.llm import Message
from ipsis.rag.assistant import (
    Assistant,
    Checking,
    Final,
    Regenerating,
    Result,
    TextDelta,
)
from ipsis.rag.search import HybridSearch, article_text
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import F_ART1, F_ART1_INC1, _repo

C = CitationState
RIGHT = "Segundo o art. 1º do CC, vale a regra."
WRONG = "Segundo o art. 99 do CC, vale a regra."
TWO_WRONG = "O art. 98 do CC e o art. 99 do CC valem."


class FakeModel:
    def __init__(self, responses: list[str], error: Exception | None = None) -> None:
        self.responses = responses
        self.calls: list[tuple[str, list[Message]]] = []
        self.error = error

    def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        self.calls.append((system, list(messages)))
        text = self.responses[len(self.calls) - 1]
        for i in range(0, len(text), 7):  # small chunks, as in streaming
            yield text[i : i + 7]
        if self.error is not None:
            raise self.error

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        raise AssertionError("unused")


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


def _assistant(
    index: BaseIndex,
    model: FakeModel,
    *,
    max_regenerations: int = 1,
    available: list[bool] | None = None,
) -> Assistant:
    config = Config(max_regenerations=max_regenerations)
    state = available if available is not None else [True]
    return Assistant(
        Validator(index, FakeLookup(None), config),
        HybridSearch(index),
        model,
        llm_available=lambda: state[0],
    )


def _events(a: Assistant, pergunta: str = "o que diz a regra do gato azul?") -> list[object]:
    return list(a.answer(pergunta))


def test_rag_context_only_with_base_text(index: BaseIndex) -> None:
    model = FakeModel([RIGHT])
    _events(_assistant(index, model), "o gato azul pula o muro?")
    ((system, messages),) = model.calls
    ((papel, content),) = messages
    assert papel == "user" and "o gato azul pula o muro?" in content
    assert article_text(index, "CC:art1") in content
    assert F_ART1 in content and F_ART1_INC1 in content
    assert "art. 1º do CC" in content  # how to cite each article of the context
    assert F_ART1 not in system


def test_rn606_checking_during_the_text_and_result_only_after(index: BaseIndex) -> None:
    events = _events(_assistant(index, FakeModel([RIGHT])))
    types = [type(e) for e in events]
    assert types[0] is TextDelta
    first_checking = types.index(Checking)
    after = types[first_checking + 1 :]
    assert TextDelta in after or types.index(Result) > first_checking
    checking = [e for e in events if isinstance(e, Checking)]
    start = RIGHT.index("art. 1º do CC")
    assert checking[-1].spans == ((start, start + len("art. 1º do CC")),)
    assert "".join(e.delta for e in events if isinstance(e, TextDelta)) == RIGHT
    assert types[-2:] == [Result, Final]


def test_rn606_finishes_only_after_validation_and_regeneration(index: BaseIndex) -> None:
    events = _events(_assistant(index, FakeModel([WRONG, RIGHT])))
    types = [type(e) for e in events]
    assert types.count(Final) == 1 and types[-1] is Final
    assert types.index(Regenerating) < types.index(Final)
    results = [e for e in events if isinstance(e, Result)]
    assert [r.version for r in results] == [1, 2]


def test_rn504_regenerates_when_there_is_a_divergente(index: BaseIndex) -> None:
    model = FakeModel([WRONG, RIGHT])
    events = _events(_assistant(index, model))
    assert len(model.calls) == 2
    final = events[-1]
    assert isinstance(final, Final) and final.version == 2
    assert [r.state for r in final.result.checked.results] == [C.CONFERIDA]


def test_rn504_without_divergente_does_not_regenerate(index: BaseIndex) -> None:
    model = FakeModel([RIGHT])
    events = _events(_assistant(index, model))
    assert len(model.calls) == 1 and not any(isinstance(e, Regenerating) for e in events)


def test_rn504_keeps_the_version_with_fewer_divergentes(index: BaseIndex) -> None:
    events = _events(_assistant(index, FakeModel([WRONG, TWO_WRONG])))
    final = events[-1]
    assert isinstance(final, Final) and final.version == 1
    assert final.result.text == WRONG


def test_rn504_tie_keeps_the_regenerated(index: BaseIndex) -> None:
    other_text = "Segundo o art. 98 do CC, vale a regra."
    final = _events(_assistant(index, FakeModel([WRONG, other_text])))[-1]
    assert isinstance(final, Final) and (final.version, final.result.text) == (2, other_text)


@pytest.mark.parametrize("maximum", [0, 1, 2])
def test_rn504_respects_max_regenerations(index: BaseIndex, maximum: int) -> None:
    model = FakeModel([WRONG] * 5)
    events = _events(_assistant(index, model, max_regenerations=maximum))
    assert len(model.calls) == 1 + maximum
    assert sum(isinstance(e, Regenerating) for e in events) == maximum


def test_rn504_regeneration_gets_explanations_and_official_texts(index: BaseIndex) -> None:
    model = FakeModel([WRONG, RIGHT])
    events = _events(_assistant(index, model))
    (r1,) = [e for e in events if isinstance(e, Result) and e.version == 1]
    (divergent,) = r1.checked.results
    assert divergent.state is C.DIVERGENTE and divergent.candidates
    _, messages = model.calls[1]
    assert messages[:2] == [model.calls[0][1][0], ("assistant", WRONG)]
    papel, returned = messages[2]
    assert papel == "user"
    assert "art. 99 do CC" in returned and divergent.explanation in returned
    for candidate in divergent.candidates:
        assert index.full_text(candidate).split()[0] in returned


def test_rn706_cap_reached_does_not_regenerate(index: BaseIndex) -> None:
    available = [True]
    model = FakeModel([WRONG, RIGHT])
    a = _assistant(index, model, available=available)
    generator = a.answer("pergunta")
    events = []
    for e in generator:
        events.append(e)
        if isinstance(e, TextDelta):
            available[0] = False  # the cap was reached during the first answer
    assert len(model.calls) == 1
    final = events[-1]
    assert isinstance(final, Final) and final.version == 1


def test_rn504_regeneration_failure_keeps_the_first(index: BaseIndex) -> None:
    model = FakeModel([WRONG, RIGHT])
    a = _assistant(index, model)
    original = model.generate

    def generate(system: str, messages: Sequence[Message]) -> Iterator[str]:
        if model.calls:
            model.calls.append((system, list(messages)))
            raise RuntimeError("provider down")
        yield from original(system, messages)

    model.generate = generate  # type: ignore[method-assign]
    events = _events(a)
    final = events[-1]
    assert isinstance(final, Final) and final.version == 1 and final.result.text == WRONG


# --- Surviving mutants of RN-5xx/RN-6xx ---------------------------------------------------------

OUT_OF_BASE = "art. 1º da Lei nº 9.999/1999"


def test_rn504_fora_da_base_does_not_regenerate(index: BaseIndex) -> None:
    """RN-504: regenerates when the answer has "ao menos uma citação DIVERGENTE". The norm here
    is out of the base with LexML unavailable (RN-402, step 1c), which is not DIVERGENTE (see
    also RN-407)."""
    model = FakeModel([f"Segundo o {OUT_OF_BASE}, vale a regra.", RIGHT])
    events = _events(_assistant(index, model))
    (r,) = [e for e in events if isinstance(e, Result)]
    assert [x.state for x in r.checked.results] == [C.FORA_DA_BASE]
    assert len(model.calls) == 1 and not any(isinstance(e, Regenerating) for e in events)


def test_rn504_feedback_lists_only_the_divergentes(index: BaseIndex) -> None:
    """RN-504: "O LLM recebe a lista de citações divergentes"; a FORA_DA_BASE (step 1c) is not
    one."""
    model = FakeModel([f"{WRONG} Veja o {OUT_OF_BASE}.", RIGHT])
    events = _events(_assistant(index, model))
    first = next(e for e in events if isinstance(e, Result))
    assert [x.state for x in first.checked.results] == [C.DIVERGENTE, C.FORA_DA_BASE]
    _, messages = model.calls[1]
    role, returned = messages[2]
    assert role == "user"
    assert "art. 99 do CC" in returned and "9.999" not in returned


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


def test_rn701_regeneration_failure_keeps_the_text_out_of_the_log(
    index: BaseIndex, caplog: pytest.LogCaptureFixture
) -> None:
    """RN-701: "Textos enviados e respostas geradas NÃO DEVEM ser persistidos, nem em log". A
    provider error can carry the text it was sent."""
    sentinel = "frase sentinela que nao pode aparecer em log"

    class FailsOnRegeneration(FakeModel):
        def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
            if self.calls:
                raise RuntimeError(sentinel)
            return super().generate(system, messages)

    with caplog.at_level(logging.DEBUG):
        events = _events(_assistant(index, FailsOnRegeneration([WRONG])))
    assert isinstance(events[-1], Final)
    assert "RuntimeError" in caplog.text and sentinel not in caplog.text
