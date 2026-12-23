"""Validator on the real base and the test set (RN-402, RN-502, RN-804, RN-805, RN-808)."""

import json
from pathlib import Path

import pytest

from evaluation.model import Case, read_cases
from evaluation.run import CASES, REPORTS_DIR, evaluate, main, make_validator, summary
from ipsis.base.ids import canonical_id
from ipsis.citations.extraction import extract_by_rule
from ipsis.citations.normalization import normalize_citation
from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import CitationState, ErrorType
from ipsis.validator.explanations import Reason, explain
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator


@pytest.fixture(scope="module")
def validator(base_index: BaseIndex) -> Validator:
    return make_validator(config=Config(), index=base_index)


@pytest.fixture(scope="module")
def cases() -> list[Case]:
    return read_cases(CASES)


def test_rn502_correction_new_text_maps_back_to_the_same_id(validator: Validator) -> None:
    """The `new` text of the T3, T4 and T7 corrections, extracted back, points to the corrected
    provision."""
    for id_ in validator.index.provisions:
        written = write_id(id_)
        (c,) = extract_by_rule(written)
        n = normalize_citation(c, today=validator.index.base_date)
        assert n.provision_id is not None, written
        assert canonical_id(n.provision_id) == id_, written


def test_rn503_correction_in_list_item_becomes_divergente(validator: Validator) -> None:
    """The expanded items share the span: correcting one would erase the other (RN-403, RN-505)."""
    results = validator.validate_text("Ver art. 5º, §§ LXXVIII e LXXIX, da CF.")
    assert len(results) == 2
    for r, target in zip(results, ("CF:art5.inc78", "CF:art5.inc79"), strict=True):
        assert (r.state, r.errors, r.correction) == (
            CitationState.DIVERGENTE,
            (ErrorType.T7,),
            None,
        )
        assert r.candidates == (target,)
        prefix = explain(Reason.CORRECTION_IN_LIST, new="\0").split("\0")[0]
        assert r.explanation.startswith(prefix)


def test_rn804_injected_set_equals_gold(validator: Validator, cases: list[Case]) -> None:
    r = summary(evaluate(cases, validator), Config())
    assert r["casos_errados"] == []
    assert r["recall_extracao"] == 1.0
    assert r["correcoes"]["corretas"] == r["correcoes"]["esperadas"] > 0


def test_rn805_no_wrongful_correction(validator: Validator, cases: list[Case]) -> None:
    r = summary(evaluate(cases, validator), Config())
    assert r["correcoes_indevidas"]["contagem"] == 0
    assert r["correcoes_indevidas"]["taxa"] <= Config().wrongful_correction_limit
    assert r["corrigida_onde_ouro_e_divergente"] == 0


def test_rn804_versioned_summary_matches_a_fresh_run(
    validator: Validator, cases: list[Case]
) -> None:
    """The versioned `resumo.json` is the RN-808 reference that CI compares the next PRs with, and
    the source of the README numbers. A change that moves the metrics without rerunning
    `evaluation.run` would leave both stale."""
    fresh = json.loads(json.dumps(summary(evaluate(cases, validator), Config())))
    versioned = json.loads((REPORTS_DIR / "resumo.json").read_text(encoding="utf-8"))
    assert fresh == versioned, "run `uv run python -m evaluation.run` and commit resumo.json"


def test_rn808_fails_if_wrongful_corrections_rise(tmp_path: Path) -> None:
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps({"correcoes_indevidas": {"contagem": -1}}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 1
    ref.write_text(json.dumps({"portao_rn808": -1}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 1
    ref.write_text(json.dumps({"correcoes_indevidas": {"contagem": 0}}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 0
    assert main(["--sem-gravar", "--comparar-com", str(tmp_path / "nao_existe.json")]) == 0


def test_rn804_report_and_summary_written(tmp_path: Path) -> None:
    assert main(["--saida", str(tmp_path)]) == 0
    summary_json = json.loads((tmp_path / "resumo.json").read_text(encoding="utf-8"))
    assert "latencia" not in json.dumps(summary_json)  # deterministic summary
    (md,) = tmp_path.glob("*.md")
    text = md.read_text(encoding="utf-8")
    assert "Correções indevidas" in text and "p50" in text
