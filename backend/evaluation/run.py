"""Evaluation run (RN-804, RN-805, RN-808).

Reads the test set, extracts (rules only), normalizes and validates each case, and writes:
- `evaluation/relatorios/<date>.md`: the readable report (in Portuguese, like the README);
- `evaluation/relatorios/resumo.json`: deterministic metrics (no latency), compared in CI.

With `--comparar-com <resumo.json>`, it exits with code 1 if the wrongful-correction count goes
up against the reference (RN-808).

    uv run python -m evaluation.run
    uv run python -m evaluation.run --comparar-com /tmp/resumo_main.json --sem-gravar
"""

import argparse
import json
import statistics
import sys
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from evaluation.model import Case, GoldCitation, read_cases
from ipsis.assembly import build_index, build_validator
from ipsis.base.lexml import LexmlNormLookup, LexmlResolver, StoredLookup
from ipsis.clock import today_in_brazil
from ipsis.config import Config, load_config
from ipsis.domain import CitationState, ErrorType, ValidationResult
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import Validator

ROOT = Path(__file__).resolve().parents[2]
BASE_DIR = ROOT / "dados" / "base"
EVALUATION_DIR = Path(__file__).resolve().parent
CASES = EVALUATION_DIR / "dados" / "injetados.jsonl"
LOOKUPS = EVALUATION_DIR / "dados" / "consultas_lexml.json"
REPORTS_DIR = EVALUATION_DIR / "relatorios"
TYPES = (
    ErrorType.T1,
    ErrorType.T2,
    ErrorType.T3,
    ErrorType.T4,
    ErrorType.T5,
    ErrorType.T6,
    ErrorType.T7,
    ErrorType.T9,
)
CORRIGIDA = CitationState.CORRIGIDA


@dataclass(slots=True)
class Counts:
    """The run's accumulators."""

    gold_citations: int = 0
    extracted_from_gold: int = 0
    extras: int = 0  # extracted citations that are not in the gold set
    extras_corrected: int = 0
    right_state: int = 0
    confusion: Counter[tuple[str, str]] = field(default_factory=Counter)
    by_type: dict[str, Counter[str]] = field(default_factory=dict)  # vp, fp, fn
    corrected: int = 0
    expected_corrections: int = 0
    right_corrections: int = 0  # CORRIGIDA to the gold target, where the gold is CORRIGIDA
    wrongful_in_correct: int = 0
    wrongful_wrong_target: int = 0
    corrected_where_gold_divergent: int = 0
    by_transformation: dict[str, Counter[bool]] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)


def _target(r: ValidationResult) -> str | None:
    return r.correction.provision_id if r.correction else r.provision_id


def _compare(gold: GoldCitation, r: ValidationResult | None, k: Counts) -> bool:
    predicted = set(r.errors) if r else set()
    for t in TYPES:
        c = k.by_type.setdefault(t.value, Counter())
        expected = t in gold.errors
        if expected and t in predicted:
            c["vp"] += 1
        elif expected:
            c["fn"] += 1
        elif t in predicted:
            c["fp"] += 1
    state = r.state.value if r else "NAO_EXTRAIDA"
    k.confusion[(gold.state.value, state)] += 1
    if gold.state is CORRIGIDA:
        k.expected_corrections += 1
    right = r is not None and r.state is gold.state and set(r.errors) == set(gold.errors)
    if r is not None and r.state is CORRIGIDA:
        k.corrected += 1
        target = _target(r)
        if not gold.errors:
            k.wrongful_in_correct += 1
        elif target != gold.correct_provision:
            k.wrongful_wrong_target += 1
        elif gold.state is CORRIGIDA:
            k.right_corrections += 1
        if gold.state is CitationState.DIVERGENTE:
            k.corrected_where_gold_divergent += 1
        right = right and target == gold.correct_provision
    return right


def evaluate(cases: list[Case], validator: Validator) -> Counts:
    """RN-804: compares each citation's result with the gold label."""
    k = Counts()
    for case in cases:
        start = time.perf_counter()
        results = validator.validate_text(case.text)
        k.latencies_ms.append((time.perf_counter() - start) * 1000)
        # The items of a list share one span (RN-203): within a span, the gold citations and the
        # extracted ones are matched in reading order.
        by_position: dict[tuple[int, int], deque[ValidationResult]] = defaultdict(deque)
        for extracted in results:
            by_position[(extracted.citation.start, extracted.citation.end)].append(extracted)
        case_right = True
        for gold in case.citations:
            k.gold_citations += 1
            queue = by_position.get((gold.start, gold.end))
            r = queue.popleft() if queue else None
            k.extracted_from_gold += r is not None
            right = _compare(gold, r, k)
            k.right_state += right
            case_right = case_right and right
        for extracted in (x for left in by_position.values() for x in left):
            k.extras += 1  # extracted, with no gold citation left in its span
            k.extras_corrected += extracted.state is CORRIGIDA
        key = case.transformation.value if case.transformation else case.source.value
        k.by_transformation.setdefault(key, Counter())[case_right] += 1
        if not case_right:
            k.failures.append(case.id)
    return k


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def summary(k: Counts, config: Config) -> dict[str, Any]:
    """The run's deterministic metrics (RN-804), without latency. The keys are those of
    `resumo.json`, compared in CI."""
    wrongful = k.wrongful_in_correct + k.wrongful_wrong_target + k.extras_corrected
    total_corrected = k.corrected + k.extras_corrected  # RN-804: "total de CORRIGIDA"
    detection = {
        t: {
            "precisao": _ratio(c["vp"], c["vp"] + c["fp"]),
            "recall": _ratio(c["vp"], c["vp"] + c["fn"]),
            "vp": c["vp"],
            "fp": c["fp"],
            "fn": c["fn"],
        }
        for t, c in sorted(k.by_type.items())
    }
    return {
        "citacoes_ouro": k.gold_citations,
        "recall_extracao": _ratio(k.extracted_from_gold, k.gold_citations),
        "citacoes_extras": k.extras,
        "estado_certo": k.right_state,
        "acuracia_estado": _ratio(k.right_state, k.gold_citations),
        "deteccao": detection,
        "correcoes": {
            "total": total_corrected,
            "esperadas": k.expected_corrections,
            "corretas": k.right_corrections,
            "taxa_acerto": _ratio(k.right_corrections, k.expected_corrections),
            "precisao": _ratio(k.right_corrections, k.corrected),
        },
        "correcoes_indevidas": {
            "contagem": wrongful,
            "taxa": _ratio(wrongful, total_corrected) if total_corrected else 0.0,
            "em_citacao_correta": k.wrongful_in_correct,
            "alvo_diferente_do_ouro": k.wrongful_wrong_target,
            "em_citacao_fora_do_ouro": k.extras_corrected,
            "limite_rn805": config.wrongful_correction_limit,
        },
        "corrigida_onde_ouro_e_divergente": k.corrected_where_gold_divergent,
        # RN-808: the CI gate adds RN-804's wrongful corrections and the CORRIGIDA where the gold
        # is DIVERGENTE, which RN-804's formula misses when the target matches the gold.
        "portao_rn808": wrongful + k.corrected_where_gold_divergent,
        "por_transformacao": {
            t: {"casos": c[True] + c[False], "certos": c[True]}
            for t, c in sorted(k.by_transformation.items())
        },
        "custo_por_resposta_usd": 0.0,
        "casos_errados": k.failures,
    }


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def report_md(r: dict[str, Any], k: Counts, date: str, cases: Path) -> str:
    """The readable report. Its text is project documentation, in Portuguese like the README."""
    lat = sorted(k.latencies_ms)
    p50 = statistics.median(lat) if lat else 0.0
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0.0
    wrongful = r["correcoes_indevidas"]
    corrections = r["correcoes"]
    lines = [
        f"# Avaliação — {date}",
        "",
        f"Conjunto: `{cases.relative_to(ROOT) if cases.is_relative_to(ROOT) else cases}`, "
        f"{r['citacoes_ouro']} citações. Extração só por regras; sem LLM.",
        "",
        "## Resumo (RN-804)",
        "",
        "| Métrica | Valor |",
        "| --- | --- |",
        f"| Recall da extração | {_pct(r['recall_extracao'])} |",
        f"| Estado e erros iguais ao ouro | {_pct(r['acuracia_estado'])} "
        f"({r['estado_certo']}/{r['citacoes_ouro']}) |",
        f"| Correções feitas | {corrections['total']} |",
        f"| Taxa de acerto das correções | {_pct(corrections['taxa_acerto'])} "
        f"({corrections['corretas']}/{corrections['esperadas']}) |",
        f"| **Correções indevidas** | **{wrongful['contagem']}** "
        f"(taxa {_pct(wrongful['taxa'])}; limite RN-805: {_pct(wrongful['limite_rn805'])}) |",
        f"| CORRIGIDA onde o ouro é DIVERGENTE | {r['corrigida_onde_ouro_e_divergente']} |",
        f"| Citações extraídas fora do ouro | {r['citacoes_extras']} |",
        f"| Latência por caso (p50 / p95) | {p50:.1f} ms / {p95:.1f} ms |",
        "| Custo por resposta | US$ 0,00 (sem LLM) |",
        "",
        "## Detecção por tipo de erro",
        "",
        "| Tipo | Precisão | Recall | VP | FP | FN |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t, d in r["deteccao"].items():
        lines.append(
            f"| {t} | {_pct(d['precisao'])} | {_pct(d['recall'])} "
            f"| {d['vp']} | {d['fp']} | {d['fn']} |"
        )
    lines += ["", "## Por transformação", "", "| Transformação | Certos |", "| --- | --- |"]
    for t, d in r["por_transformacao"].items():
        lines.append(f"| {t} | {d['certos']}/{d['casos']} |")
    lines += ["", "## Estado esperado × obtido", "", "| Ouro | Obtido | Citações |"]
    lines.append("| --- | --- | --- |")
    for (expected, obtained), n in sorted(k.confusion.items()):
        lines.append(f"| {expected} | {obtained} | {n} |")
    if r["casos_errados"]:
        lines += ["", "## Casos com resultado diferente do ouro", ""]
        lines += [f"- `{c}`" for c in r["casos_errados"]]
    lines += [
        "",
        "Correção indevida (RN-804) = CORRIGIDA em citação correta + CORRIGIDA para alvo "
        "diferente do ouro; aqui também conta CORRIGIDA em citação extraída fora do ouro.",
        "",
        "O conjunto atual tem só erros injetados (RN-803), gerados da mesma base e com as mesmas "
        "formas de escrita que a extração reconhece. O número mede a coerência com as RN, não o "
        "desempenho em respostas reais de LLMs, que dependem de rotulagem humana (RN-802).",
        "",
    ]
    return "\n".join(lines)


def make_validator(
    *, network: bool = False, config: Config | None = None, index: BaseIndex | None = None
) -> Validator:
    """The validator over the versioned base, with the stored LexML answers (RN-806). `index`
    reuses an index already built from `dados/base/` (the tests share one)."""
    stored = StoredLookup(LOOKUPS, LexmlResolver() if network else None)
    return build_validator(index or build_index(BASE_DIR), LexmlNormLookup(stored), config)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--casos", dest="cases", type=Path, default=CASES, help="test set (JSONL)")
    p.add_argument(
        "--saida", dest="output", type=Path, default=REPORTS_DIR, help="report directory"
    )
    p.add_argument(
        "--comparar-com", dest="compare_with", type=Path, help="reference resumo.json (RN-808)"
    )
    p.add_argument(
        "--sem-gravar", dest="no_write", action="store_true", help="write no report or summary"
    )
    p.add_argument(
        "--rede", dest="network", action="store_true", help="query LexML for what is missing"
    )
    a = p.parse_args(argv)

    config = load_config()
    validator = make_validator(network=a.network, config=config)
    cases = read_cases(a.cases)
    k = evaluate(cases, validator)
    r = summary(k, config)
    date = today_in_brazil().isoformat()
    if not a.no_write:
        a.output.mkdir(parents=True, exist_ok=True)
        (a.output / f"{date}.md").write_text(report_md(r, k, date, a.cases), encoding="utf-8")
        (a.output / "resumo.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    wrongful = r["correcoes_indevidas"]["contagem"]
    gate = r["portao_rn808"]
    print(
        f"citations: {r['citacoes_ouro']} · extraction recall: {_pct(r['recall_extracao'])} · "
        f"right state: {_pct(r['acuracia_estado'])} · corrections: {r['correcoes']['total']} · "
        f"wrongful: {wrongful} · CORRIGIDA where the gold is DIVERGENTE: "
        f"{r['corrigida_onde_ouro_e_divergente']}"
    )
    if a.compare_with is not None:
        if not a.compare_with.exists():
            print(f"reference {a.compare_with} does not exist; nothing to compare")
            return 0
        ref = json.loads(a.compare_with.read_text(encoding="utf-8"))
        previous = (
            ref["portao_rn808"] if "portao_rn808" in ref else ref["correcoes_indevidas"]["contagem"]
        )
        if gate > previous:
            print(f"FAILURE (RN-808): wrongful corrections went up from {previous} to {gate}")
            return 1
        print(f"wrongful corrections (RN-808 gate): {gate} (reference: {previous})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
