"""RN-804: how the evaluation matches each gold citation with an extracted one, and RN-407:
FORA_DA_BASE is not counted as an error.

The items of a list ("arts. 5º e 6º da CF") are separate citations that share one span (RN-203).
The injected set has one citation per case, but the hand-labeled sets of RN-802 will have lists.
Article numbers are checked against the versioned base, not typed from memory (RN-806).
"""

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from evaluation import run
from evaluation.model import NONEXISTENT, Case, CaseSource, GoldCitation, Transformation
from evaluation.run import Counts, evaluate, make_validator, report_md, summary
from ipsis.assembly import build_validator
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
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator

from .conftest import FakeLookup

TEXT = "Veja os arts. 5º e 300 da CF."
SPAN = "arts. 5º e 300 da CF"
START = TEXT.index(SPAN)
END = START + len(SPAN)


@pytest.fixture(scope="module")
def validator(base_index: BaseIndex) -> Validator:
    assert "CF:art5" in base_index.provisions
    assert "CF:art300" not in base_index.provisions  # T2: the list's second item does not exist
    return make_validator(config=Config(), index=base_index)


def _gold(provision: str, state: CitationState, *errors: ErrorType) -> GoldCitation:
    correct = provision if state is CitationState.CONFERIDA else "inexistente"
    return GoldCitation(START, END, SPAN, None, correct, state, errors, provision)


ART5 = _gold("CF:art5", CitationState.CONFERIDA)
ART300 = _gold("CF:art300", CitationState.DIVERGENTE, ErrorType.T2)


def _case(*citations: GoldCitation) -> Case:
    return Case("lista", CaseSource.LLM_LABELED, TEXT, citations)


def test_rn804_list_items_sharing_a_span_are_matched_in_order(validator: Validator) -> None:
    k = evaluate([_case(ART5, ART300)], validator)
    r = summary(k, Config())
    assert r["citacoes_ouro"] == 2 and r["recall_extracao"] == 1.0
    assert r["estado_certo"] == 2, k.confusion
    assert r["citacoes_extras"] == 0
    assert r["deteccao"]["T2"] == {"precisao": 1.0, "recall": 1.0, "vp": 1, "fp": 0, "fn": 0}
    assert k.failures == []


def test_rn804_list_item_without_gold_label_is_an_extra(validator: Validator) -> None:
    k = evaluate([_case(ART5)], validator)
    r = summary(k, Config())
    assert r["citacoes_ouro"] == 1 and r["estado_certo"] == 1
    assert r["citacoes_extras"] == 1  # the second item was extracted but has no gold label


# RN-407: a complementary law outside the base, in the written form of test_base_lexml_lookup.py.
# The lookup confirms that the law exists (RN-402, step 1a), as the generator does for its
# FORA_DA_BASE cases, so the state does not depend on the stored LexML answers.
OUT_SPAN = "art. 3º da Lei Complementar nº 999, de 2020"
OUT_TEXT = f"Veja o {OUT_SPAN}."


@pytest.fixture(scope="module")
def out_of_base_validator(base_index: BaseIndex) -> Validator:
    validator = build_validator(base_index, FakeLookup(True), Config())
    [result] = validator.validate_text(OUT_TEXT)
    assert (result.state, result.errors) == (CitationState.FORA_DA_BASE, ())  # precondition
    return validator


def _out_of_base_case() -> Case:
    start = OUT_TEXT.index(OUT_SPAN)
    end = start + len(OUT_SPAN)
    gold = GoldCitation(start, end, OUT_SPAN, None, None, CitationState.FORA_DA_BASE)
    return Case(
        "fora", CaseSource.INJECTED, OUT_TEXT, (gold,), transformation=Transformation.FORA_DA_BASE
    )


def test_rn407_expected_fora_da_base_is_right_and_not_a_detection_failure(
    out_of_base_validator: Validator,
) -> None:
    k = evaluate([_out_of_base_case()], out_of_base_validator)
    r = summary(k, Config())
    assert r["recall_extracao"] == 1.0 and r["citacoes_extras"] == 0
    assert r["estado_certo"] == 1 and k.confusion == {("FORA_DA_BASE", "FORA_DA_BASE"): 1}
    assert r["casos_errados"] == []
    assert set(r["deteccao"]) == {t.value for t in ErrorType} - {"T8"}  # T8 is experimental
    for error_type, counts in r["deteccao"].items():
        assert (counts["vp"], counts["fp"], counts["fn"]) == (0, 0, 0), error_type
    assert r["correcoes"]["total"] == 0 and r["correcoes"]["esperadas"] == 0
    assert r["correcoes_indevidas"]["contagem"] == 0 and r["portao_rn808"] == 0


def test_rn407_fora_da_base_does_not_change_detection_or_correction_metrics(
    out_of_base_validator: Validator,
) -> None:
    without = summary(evaluate([_case(ART5, ART300)], out_of_base_validator), Config())
    both = [_case(ART5, ART300), _out_of_base_case()]
    with_it = summary(evaluate(both, out_of_base_validator), Config())
    assert with_it["citacoes_ouro"] == without["citacoes_ouro"] + 1
    for key in ("deteccao", "correcoes", "correcoes_indevidas", "portao_rn808", "casos_errados"):
        assert with_it[key] == without[key], key


def test_rn407_unlabeled_fora_da_base_extra_is_not_an_error(
    out_of_base_validator: Validator,
) -> None:
    """An extracted FORA_DA_BASE citation without a gold label only adds an extra: every other
    metric is the same as without it."""
    without = summary(evaluate([_case(ART5, ART300)], out_of_base_validator), Config())
    case = Case("lista", CaseSource.LLM_LABELED, f"{TEXT} {OUT_TEXT}", (ART5, ART300))
    with_it = summary(evaluate([case], out_of_base_validator), Config())
    assert with_it["citacoes_extras"] == without["citacoes_extras"] + 1
    assert {key for key in with_it if with_it[key] != without[key]} == {"citacoes_extras"}


# --- Surviving mutants of RN-8xx ---

# The metrics are tested on made-up results and gold labels: a fake validator returns one result
# per made-up word. The IDs only identify targets; no law text is used (RN-806).

CONFERIDA, CORRIGIDA = CitationState.CONFERIDA, CitationState.CORRIGIDA
DIVERGENTE = CitationState.DIVERGENTE


@dataclass(frozen=True)
class _Made:
    """One made-up citation: its gold label and the result the fake validator gives."""

    gold_state: CitationState
    gold_provision: str
    gold_errors: tuple[ErrorType, ...]
    state: CitationState
    errors: tuple[ErrorType, ...] = ()
    target: str | None = None  # where a CORRIGIDA goes
    labeled: bool = True  # False: an extra, whose result matches no gold citation


class _FakeValidator:
    def __init__(self, results: list[ValidationResult]) -> None:
        self.results = results

    def validate_text(self, text: str) -> list[ValidationResult]:
        return self.results


def _run(*made: _Made) -> Counts:
    words = [f"zorbo{i}" for i in range(len(made))]
    text = " ".join(words)
    golds, results = [], []
    for word, m in zip(words, made, strict=True):
        start = text.index(word)
        end = start + len(word)
        if m.labeled:
            golds.append(
                GoldCitation(
                    start, end, word, None, m.gold_provision, m.gold_state, m.gold_errors, None
                )
            )
        citation = Citation(
            start, end, word, CitationType.SPECIFIC, None, None, None, ExtractionMethod.RULE
        )
        correction = (
            Correction(word, "blimpo", ErrorType.T3, m.target) if m.state is CORRIGIDA else None
        )
        results.append(
            ValidationResult(
                citation, m.state, m.errors, provision_id=m.target, correction=correction
            )
        )
    case = Case("zorbo", CaseSource.INJECTED, text, tuple(golds))
    return evaluate([case], _FakeValidator(results))  # type: ignore[arg-type]


RIGHT_CORRECTION = _Made(
    CORRIGIDA, "zorbo:art1", (ErrorType.T3,), CORRIGIDA, (ErrorType.T3,), "zorbo:art1"
)
WRONG_TARGET = _Made(
    CORRIGIDA, "zorbo:art1", (ErrorType.T3,), CORRIGIDA, (ErrorType.T3,), "zorbo:art2"
)
UNTOUCHED = _Made(CONFERIDA, "zorbo:art1", (), CONFERIDA)
CORRECTED_CORRECT = _Made(CONFERIDA, "zorbo:art1", (), CORRIGIDA, (ErrorType.T3,), "zorbo:art2")


def test_rn804_correcting_a_correct_citation_is_wrongful_even_to_the_gold_provision() -> None:
    """RN-804: "Taxa de correção indevida = (CORRIGIDA em citações corretas + CORRIGIDA para um
    alvo diferente do rótulo-ouro) ÷ total de CORRIGIDA." A correct citation counts whatever the
    target."""
    k = _run(_Made(CONFERIDA, "zorbo:art1", (), CORRIGIDA, (ErrorType.T3,), "zorbo:art1"))
    r = summary(k, Config())
    assert r["correcoes_indevidas"]["contagem"] == 1
    assert r["correcoes_indevidas"]["em_citacao_correta"] == 1
    assert r["correcoes"]["corretas"] == 0


def test_rn804_another_target_is_wrongful_when_the_gold_expects_divergente() -> None:
    """RN-804: "CORRIGIDA para um alvo diferente do rótulo-ouro", whatever state the gold label
    expects (here, a provision that does not exist)."""
    k = _run(_Made(DIVERGENTE, NONEXISTENT, (ErrorType.T2,), CORRIGIDA, (), "zorbo:art2"))
    r = summary(k, Config())
    assert r["correcoes_indevidas"]["contagem"] == 1
    assert r["correcoes_indevidas"]["alvo_diferente_do_ouro"] == 1


def test_rn801_rn804_correction_where_the_gold_expects_divergente_is_not_a_right_correction() -> (
    None
):
    """RN-801: the gold label gives the "estado esperado". Where it is DIVERGENTE, a CORRIGIDA is
    not a right correction (RN-804), even to the gold provision."""
    gold_divergent = _Made(
        DIVERGENTE, "zorbo:art1", (ErrorType.T3,), CORRIGIDA, (ErrorType.T3,), "zorbo:art1"
    )
    r = summary(_run(gold_divergent), Config())
    assert r["correcoes"]["total"] == 1
    assert r["correcoes"]["corretas"] == 0 and r["correcoes"]["esperadas"] == 0


def test_rn804_wrongful_rate_is_divided_by_the_corrections_made() -> None:
    """RN-804: "÷ total de CORRIGIDA", not by the citations of the set nor by the corrections
    the gold labels expect: 3 made, 2 expected and 4 citations give three different rates."""
    made = (RIGHT_CORRECTION, WRONG_TARGET, CORRECTED_CORRECT, UNTOUCHED)
    r = summary(_run(*made), Config())
    assert (r["correcoes"]["total"], r["correcoes"]["esperadas"]) == (3, 2)
    assert r["correcoes_indevidas"]["contagem"] == 2
    assert r["correcoes_indevidas"]["taxa"] == 0.6667


# An extracted citation with no gold label: its gold fields are not read.
EXTRA_CORRECTION = _Made(
    CONFERIDA, "zorbo:art1", (), CORRIGIDA, (ErrorType.T3,), "zorbo:art2", labeled=False
)


@pytest.mark.parametrize(
    ("made", "total", "rate"),
    [
        ((EXTRA_CORRECTION,), 1, 1.0),
        ((RIGHT_CORRECTION, EXTRA_CORRECTION), 2, 0.5),
        ((RIGHT_CORRECTION, EXTRA_CORRECTION, EXTRA_CORRECTION), 3, 0.6667),
    ],
    ids=["extra_alone", "right_and_extra", "right_and_two_extras"],
)
def test_rn804_total_of_corrigida_includes_the_ones_without_a_gold_label(
    made: tuple[_Made, ...], total: int, rate: float
) -> None:
    """RN-804: "Taxa de correção indevida = (CORRIGIDA em citações corretas + CORRIGIDA para um
    alvo diferente do rótulo-ouro) ÷ total de CORRIGIDA." The total is every CORRIGIDA of the
    run, so the wrongful count never exceeds it and the rate never goes above 1."""
    r = summary(_run(*made), Config())
    wrongful = r["correcoes_indevidas"]
    assert r["correcoes"]["total"] == total
    assert wrongful["contagem"] == sum(not m.labeled for m in made)
    assert wrongful["em_citacao_fora_do_ouro"] == wrongful["contagem"]
    assert wrongful["contagem"] <= r["correcoes"]["total"]
    assert wrongful["taxa"] == rate


def test_rn804_detection_precision_and_recall_per_error_type() -> None:
    """RN-804: "precisão e recall da detecção, por tipo de erro". One hit, one false alarm and two
    misses of T5 keep the two ratios apart."""
    t5 = (ErrorType.T5,)
    hit = _Made(DIVERGENTE, "zorbo:art1", t5, DIVERGENTE, t5)
    alarm = _Made(CONFERIDA, "zorbo:art1", (), DIVERGENTE, t5)
    miss = _Made(DIVERGENTE, "zorbo:art1", t5, CONFERIDA)
    r = summary(_run(hit, alarm, miss, miss), Config())
    assert r["deteccao"]["T5"] == {
        "precisao": 0.5,
        "recall": 0.3333,
        "vp": 1,
        "fp": 1,
        "fn": 2,
    }


def test_rn805_summary_carries_the_configured_limit() -> None:
    """RN-805: "A taxa de correção indevida no conjunto completo precisa ficar ≤
    `LIMITE_CORRECAO_INDEVIDA`." The limit shown next to the rate is that parameter."""
    r = summary(_run(UNTOUCHED), Config(wrongful_correction_limit=0.25))
    assert r["correcoes_indevidas"]["limite_rn805"] == 0.25


def test_rn804_report_gives_the_absolute_count_of_wrongful_corrections(tmp_path: Path) -> None:
    """RN-804: "taxa e contagem absoluta de correções indevidas"."""
    k = _run(RIGHT_CORRECTION, WRONG_TARGET, CORRECTED_CORRECT)  # 3 made, 2 expected
    text = report_md(summary(k, Config()), k, "2000-01-01", tmp_path / "casos.jsonl")
    assert "| **Correções indevidas** | **2** (taxa 66.7%;" in text


def test_rn804_report_gives_latency_p50_p95_and_cost_per_answer(tmp_path: Path) -> None:
    """RN-804: "latência p50 e p95; custo por resposta". With 90 latencies of 1 ms and 10 of
    100 ms, the median is 1 and the 95th percentile is 100 under any percentile definition."""
    k = _run(UNTOUCHED)
    k.latencies_ms = [100.0] * 10 + [1.0] * 90
    r = summary(k, Config())
    text = report_md(r, k, "2000-01-01", tmp_path / "casos.jsonl")
    assert "| Latência por caso (p50 / p95) | 1.0 ms / 100.0 ms |" in text
    assert "| Custo por resposta |" in text
    assert r["custo_por_resposta_usd"] == 0.0  # rules only, no LLM


def test_rn804_latency_is_recorded_in_milliseconds(monkeypatch: pytest.MonkeyPatch) -> None:
    """RN-804: "latência p50 e p95"; the report labels the values in ms."""
    ticks = iter([10.0, 10.25])
    monkeypatch.setattr(run, "time", SimpleNamespace(perf_counter=lambda: next(ticks)))
    assert _run(UNTOUCHED).latencies_ms == [250.0]
