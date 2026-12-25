"""RN-804: how the evaluation matches each gold citation with an extracted one.

The items of a list ("arts. 5º e 6º da CF") are separate citations that share one span (RN-203).
The injected set has one citation per case, but the hand-labeled sets of RN-802 will have lists.
Article numbers are checked against the versioned base, not typed from memory (RN-806).
"""

import pytest

from evaluation.model import Case, CaseSource, GoldCitation, Transformation
from evaluation.run import evaluate, make_validator, summary
from ipsis.config import Config
from ipsis.domain import CitationState, ErrorType
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator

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
# The stored LexML lookups have no answer for it, so RN-402 step 1c gives FORA_DA_BASE.
OUT_SPAN = "art. 3º da Lei Complementar nº 999, de 2020"
OUT_TEXT = f"Veja o {OUT_SPAN}."


def _out_of_base_case() -> Case:
    start = OUT_TEXT.index(OUT_SPAN)
    end = start + len(OUT_SPAN)
    gold = GoldCitation(start, end, OUT_SPAN, None, None, CitationState.FORA_DA_BASE)
    return Case(
        "fora", CaseSource.INJECTED, OUT_TEXT, (gold,), transformation=Transformation.FORA_DA_BASE
    )


def test_rn407_expected_fora_da_base_is_right_and_not_a_detection_failure(
    validator: Validator,
) -> None:
    k = evaluate([_out_of_base_case()], validator)
    r = summary(k, Config())
    assert r["recall_extracao"] == 1.0 and r["citacoes_extras"] == 0
    assert r["estado_certo"] == 1, k.confusion
    assert r["casos_errados"] == []
    for error_type, counts in r["deteccao"].items():
        assert (counts["vp"], counts["fp"], counts["fn"]) == (0, 0, 0), error_type
    assert r["correcoes"]["total"] == 0 and r["correcoes"]["esperadas"] == 0
    assert r["correcoes_indevidas"]["contagem"] == 0 and r["portao_rn808"] == 0


def test_rn407_fora_da_base_falls_only_in_its_own_bucket(validator: Validator) -> None:
    k = evaluate([_out_of_base_case()], validator)
    r = summary(k, Config())
    assert k.confusion == {("FORA_DA_BASE", "FORA_DA_BASE"): 1}
    assert r["por_transformacao"] == {"FORA_DA_BASE": {"casos": 1, "certos": 1}}


def test_rn407_fora_da_base_does_not_change_detection_or_correction_metrics(
    validator: Validator,
) -> None:
    without = summary(evaluate([_case(ART5, ART300)], validator), Config())
    both = [_case(ART5, ART300), _out_of_base_case()]
    with_it = summary(evaluate(both, validator), Config())
    assert with_it["citacoes_ouro"] == without["citacoes_ouro"] + 1
    for key in ("deteccao", "correcoes", "correcoes_indevidas", "portao_rn808", "casos_errados"):
        assert with_it[key] == without[key], key


def test_rn407_unlabeled_fora_da_base_extra_is_not_an_error(validator: Validator) -> None:
    case = Case("extra", CaseSource.LLM_LABELED, f"{TEXT} {OUT_TEXT}", (ART5, ART300))
    k = evaluate([case], validator)
    r = summary(k, Config())
    assert r["citacoes_extras"] == 1  # extracted and validated, but without a gold label
    assert r["casos_errados"] == []
    assert r["deteccao"]["T2"] == {"precisao": 1.0, "recall": 1.0, "vp": 1, "fp": 0, "fn": 0}
    assert r["correcoes_indevidas"]["contagem"] == 0 and r["portao_rn808"] == 0
