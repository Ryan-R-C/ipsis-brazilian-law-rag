"""RN-804: how the evaluation matches each gold citation with an extracted one.

The items of a list ("arts. 5º e 6º da CF") are separate citations that share one span (RN-203).
The injected set has one citation per case, but the hand-labeled sets of RN-802 will have lists.
Article numbers are checked against the versioned base, not typed from memory (RN-806).
"""

import pytest

from evaluation.model import Case, CaseSource, GoldCitation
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
