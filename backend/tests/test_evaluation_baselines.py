"""RN-807: baselines (LLM alone, RAG without validator, RAG with validator) and the T8 sample.

The LLM is fake. Synthetic base from `test_validator` (made-up sentences, no law text,
RN-806).
"""

import json
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from evaluation.baselines import (
    ALONE_SYSTEM_PROMPT,
    QUESTIONS,
    BaselineRun,
    Question,
    RunMeter,
    Version,
    read_questions,
    report_md,
    summarize,
    t8_sample,
)
from evaluation.t8 import evaluate_t8
from ipsis.config import Config
from ipsis.llm import Message, Prices, Usage
from ipsis.rag.assistant import Assistant
from ipsis.rag.search import HybridSearch
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator
from tests.conftest import FakeLookup
from tests.test_validator import F_ART1, _repo

RIGHT = "Segundo o art. 1º do CC, vale a regra."
WRONG = "Segundo o art. 99 do CC, vale a regra."
TEST_QUESTIONS = [Question("p1", "CC", "o gato pula o muro?"), Question("p2", "CC", "e a raposa?")]


class FakeModel:
    """Alone: WRONG. RAG: `rag[0]` on the first generation, `rag[1]` on the regeneration."""

    def __init__(
        self,
        meter: RunMeter,
        rag: tuple[str, str] = (WRONG, RIGHT),
        fail_on: str | None = None,
    ) -> None:
        self.meter = meter
        self.rag = rag
        self.fail_on = fail_on
        self.calls: list[tuple[str, list[Message]]] = []

    def generate(self, system: str, messages: Sequence[Message]) -> Iterator[str]:
        self.calls.append((system, list(messages)))
        self.meter.record("m", Usage(1_000_000, 0))
        if self.fail_on is not None and self.fail_on in messages[0][1]:
            raise RuntimeError("failed")
        if system == ALONE_SYSTEM_PROMPT:
            yield WRONG
        else:
            yield self.rag[0] if len(messages) == 1 else self.rag[1]

    def generate_json(self, system: str, text: str, schema: dict[str, Any]) -> Any:
        raise AssertionError("unused")


@pytest.fixture(scope="module")
def index() -> BaseIndex:
    return BaseIndex(_repo())


def _run(index: BaseIndex, **kw: Any) -> tuple[BaselineRun, FakeModel]:
    meter = RunMeter({"m": Prices(2.0, 0.0)})
    model = FakeModel(meter, **kw)
    validator = Validator(index, FakeLookup(None), Config())
    assistant = Assistant(validator, HybridSearch(index), model)
    times = iter(float(i) for i in range(1000))
    return BaselineRun(assistant, meter, clock=lambda: next(times)), model


def _by_version(measurements: list[Any], version: Version) -> list[Any]:
    return [m for m in measurements if m.version is version]


def test_rn807_three_versions_same_questions(index: BaseIndex) -> None:
    run_, _ = _run(index)
    measurements = run_.run(TEST_QUESTIONS)
    for v in Version:
        assert [m.question_id for m in _by_version(measurements, v)] == ["p1", "p2"]


def test_rn807_llm_alone_without_base_context(index: BaseIndex) -> None:
    run_, model = _run(index)
    run_.run(TEST_QUESTIONS[:1], versions=(Version.LLM_ALONE,))
    [(system, messages)] = model.calls
    assert system == ALONE_SYSTEM_PROMPT
    assert messages == [("user", "o gato pula o muro?")]
    assert F_ART1 not in system + messages[0][1]


def test_rn807_rag_without_validator_neither_validates_nor_regenerates(index: BaseIndex) -> None:
    run_, model = _run(index)
    [m] = run_.run(TEST_QUESTIONS[:1], versions=(Version.RAG_WITHOUT_VALIDATOR,))
    [(_, messages)] = model.calls
    assert "Contexto" in messages[0][1]
    assert m.shown_text == WRONG
    assert m.problems == 1 and m.unwarned == 1


def test_rn807_rag_with_validator_measures_the_displayed_text(index: BaseIndex) -> None:
    run_, model = _run(index)
    [m] = run_.run(TEST_QUESTIONS[:1], versions=(Version.RAG_WITH_VALIDATOR,))
    assert len(model.calls) == 2  # the answer and the regeneration (RN-504)
    assert m.shown_text == RIGHT
    assert m.states == {"CONFERIDA": 1}
    assert m.problems == 0 and m.unwarned == 0


def test_rn807_marked_divergente_does_not_count_as_unwarned(index: BaseIndex) -> None:
    run_, _ = _run(index, rag=(WRONG, WRONG))
    [m] = run_.run(TEST_QUESTIONS[:1], versions=(Version.RAG_WITH_VALIDATOR,))
    assert m.problems == 1 and m.unwarned == 0


def test_rn807_cost_and_latency_per_answer(index: BaseIndex) -> None:
    run_, _ = _run(index)
    measurements = run_.run(TEST_QUESTIONS[:1])
    cost = {m.version: m.cost_usd for m in measurements}
    # Each generation costs US$ 2 on the fake meter; RAG with validator generates twice.
    assert cost == {
        Version.LLM_ALONE: 2.0,
        Version.RAG_WITHOUT_VALIDATOR: 2.0,
        Version.RAG_WITH_VALIDATOR: 4.0,
    }
    assert all(m.latency_ms == 1000.0 for m in measurements)  # fake clock: 1 s per answer


def test_rn807_cost_without_price_stays_unknown(index: BaseIndex) -> None:
    run_, model = _run(index)
    run_.meter = model.meter = RunMeter({})
    [m] = run_.run(TEST_QUESTIONS[:1], versions=(Version.LLM_ALONE,))
    assert m.cost_usd is None


def test_rn807_cap_stops_the_run_when_spending_is_unmeasured(index: BaseIndex) -> None:
    run_, model = _run(index)
    run_.meter = model.meter = RunMeter({})
    measurements = run_.run(TEST_QUESTIONS, cap_usd=100.0)
    assert len(measurements) == 1  # the first use without a price already blocks the next answer


def test_rn807_t8_sample_without_repetition(index: BaseIndex) -> None:
    run_, _ = _run(index, rag=(RIGHT, RIGHT))
    measurements = run_.run(TEST_QUESTIONS[:1])
    # Both RAG versions show the same claim on the same provision: it is sampled once.
    assert len(t8_sample(measurements, index)) == 1


def test_rn807_one_answer_failure_does_not_stop_the_run(index: BaseIndex) -> None:
    run_, _ = _run(index, fail_on="raposa")
    measurements = run_.run(TEST_QUESTIONS, versions=(Version.LLM_ALONE,))
    assert [m.failure for m in measurements] == [None, "RuntimeError"]
    r = summarize(measurements)[Version.LLM_ALONE]
    assert r["respostas"] == 1 and r["falhas"] == 1


def test_rn807_run_cap_stops_before_overrunning(index: BaseIndex) -> None:
    run_, _ = _run(index)
    measurements = run_.run(TEST_QUESTIONS, cap_usd=3.0)
    assert len(measurements) == 2  # US$ 2 + US$ 2: the third answer does not start


def test_rn807_summary_and_report(index: BaseIndex) -> None:
    run_, _ = _run(index)
    measurements = run_.run(TEST_QUESTIONS)
    r = summarize(measurements)
    assert r[Version.LLM_ALONE]["sem_aviso"] == 2
    assert r[Version.RAG_WITH_VALIDATOR]["sem_aviso"] == 0
    assert r[Version.RAG_WITH_VALIDATOR]["citacoes"] == 2
    md = report_md(r, "2026-12-03", len(TEST_QUESTIONS))
    for v in Version:
        assert v.value in md
    assert "RN-802" in md  # the notice that the measure comes from the validator itself
    assert WRONG not in md and RIGHT not in md


def test_rn807_t8_sample_only_unlabeled_conferidas(index: BaseIndex) -> None:
    run_, _ = _run(index)
    measurements = run_.run(TEST_QUESTIONS[:1])
    rows = t8_sample(measurements, index)
    assert [row["versao"] for row in rows] == [Version.RAG_WITH_VALIDATOR.value]
    [row] = rows
    assert row["dispositivo_id"] == "CC:art1"
    assert row["texto_oficial"] == index.full_text("CC:art1")
    assert "art. 1º" not in row["afirmacao"]
    assert row["rotulo"] is None


def test_rn807_versioned_questions() -> None:
    questions = read_questions(QUESTIONS)
    assert len(questions) >= 40
    assert len({p.id for p in questions}) == len(questions)
    base = Path(__file__).resolve().parents[2] / "dados" / "base" / "diplomas.json"
    statutes = {d["id"] for d in json.loads(base.read_text())["diplomas"]}
    assert {p.statute for p in questions} <= statutes
    for p in questions:  # no provision number: the question must not carry the answer
        assert "art." not in p.question.lower() and "artigo" not in p.question.lower()


def test_rn807_questions_cover_the_statutes_in_force() -> None:
    """RN-807 with RN-102: the questions cover every statute of the base that is not repealed (RAG
    only searches those); the repealed ones serve only for diagnosis and stay out."""
    base = Path(__file__).resolve().parents[2] / "dados" / "base" / "diplomas.json"
    in_force_ids = {d["id"] for d in json.loads(base.read_text())["diplomas"] if not d["revogado"]}
    by_statute = Counter(p.statute for p in read_questions(QUESTIONS))
    assert set(by_statute) == in_force_ids
    assert min(by_statute.values()) >= 10


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def test_rn806_questions_without_law_text() -> None:
    """No sequence of MIN_PALAVRAS_TEXTO_CITADO + 1 words from the questions is in the base."""
    n = Config().min_quoted_text_words + 1
    base = Path(__file__).resolve().parents[2] / "dados" / "base"
    grams: set[tuple[str, ...]] = set()
    for file_path in base.glob("*.jsonl"):
        if file_path.name.endswith(".blocos.jsonl"):
            continue
        for row in file_path.read_text(encoding="utf-8").splitlines():
            ws = _words(json.loads(row).get("texto") or "")
            grams.update(tuple(ws[i : i + n]) for i in range(len(ws) - n + 1))
    for p in read_questions(QUESTIONS):
        ws = _words(p.question)
        copied = [ws[i : i + n] for i in range(len(ws) - n + 1) if tuple(ws[i : i + n]) in grams]
        assert not copied, (p.id, copied)


class FakeJudge:
    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]:
        veredito = {"a": "NAO_SUSTENTA", "b": "SUSTENTA", "c": "NAO_SUSTENTA", "d": "INCERTO"}
        if claim == "e":
            raise RuntimeError("x")
        return {"veredito": veredito[claim], "justificativa": "j"}


def test_rn408_t8_evaluation_only_on_labeled_rows() -> None:
    def row(claim: str, label: str | None) -> dict[str, Any]:
        return {
            "afirmacao": claim,
            "dispositivo_id": "CC:art1",
            "texto_oficial": "t",
            "rotulo": label,
        }

    rows = [
        row("a", "NAO_SUSTENTA"),  # tp
        row("b", "NAO_SUSTENTA"),  # fn
        row("c", "SUSTENTA"),  # fp
        row("d", "NAO_SUSTENTA"),  # uncertain
        row("e", "SUSTENTA"),  # failure
        row("a", None),  # unlabeled: left out
    ]
    r = evaluate_t8(rows, FakeJudge(), Config(t8_experimental=True))
    assert r["rotuladas"] == 5
    # INCERTO or a failure on a NAO_SUSTENTA counts as a false negative: the error got through.
    assert (r["vp"], r["fp"], r["fn"], r["vn"]) == (1, 1, 2, 0)
    assert r["incertos"] == 1 and r["falhas"] == 1
    assert r["precisao"] == 0.5 and r["recall"] == pytest.approx(1 / 3)
    assert r["cobertura"] == 3 / 5  # rows with a SUSTENTA or NAO_SUSTENTA verdict
    assert r["latencia_p50_ms"] is not None


def test_rn408_t8_evaluation_requires_the_parameter_on() -> None:
    with pytest.raises(RuntimeError, match="T8_EXPERIMENTAL"):
        evaluate_t8([], FakeJudge(), Config())
