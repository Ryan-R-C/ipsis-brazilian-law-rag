"""T8 experiment (RN-408): measures the judge on the hand-labeled rows (RN-802).

Reads `evaluation/dados/t8_rotulos.jsonl`: the rows of the baselines sample
(`relatorios/t8_amostra-<date>.jsonl`) with the `rotulo` field filled in by a person
(SUSTENTA or NAO_SUSTENTA). Rows without a label are left out. The positive class is
NAO_SUSTENTA, the error T8 is meant to find; INCERTO and judge failures are counted apart.

It calls the provider and requires `IPSIS_T8_EXPERIMENTAL=1`; it does not run in CI.

    IPSIS_T8_EXPERIMENTAL=1 uv run python -m evaluation.t8
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from evaluation.baselines import percentile
from ipsis.config import Config
from ipsis.validator.t8 import T8Judge

EVALUATION_DIR = Path(__file__).resolve().parent
LABELS = EVALUATION_DIR / "dados" / "t8_rotulos.jsonl"
REPORTS_DIR = EVALUATION_DIR / "relatorios"
VALID_LABELS = ("SUSTENTA", "NAO_SUSTENTA")


def read_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def evaluate_t8(
    rows: Iterable[Mapping[str, Any]],
    judge: T8Judge,
    config: Config,
    *,
    official_text: Callable[[str], str] | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """RN-408: only with `T8_EXPERIMENTAL` on. INCERTO or a failure on a NAO_SUSTENTA row counts
    as a false negative (the error got through); on SUSTENTA, it does not count as a false
    positive. `official_text` rereads the provision from the base (RN-806); without it, the
    row's text is used. The result keys are the report's metric names, in Portuguese."""
    if not config.t8_experimental:
        raise RuntimeError("the T8 judge only runs with IPSIS_T8_EXPERIMENTAL on (RN-408)")
    k = dict.fromkeys(("rotuladas", "vp", "fp", "fn", "vn", "incertos", "falhas"), 0)
    latencies: list[float] = []
    for row in rows:
        label = row.get("rotulo")
        if label not in VALID_LABELS:
            continue
        k["rotuladas"] += 1
        actual = label == "NAO_SUSTENTA"
        official = official_text(row["dispositivo_id"]) if official_text else row["texto_oficial"]
        start = clock()
        try:
            verdict = judge.judge(row["afirmacao"], row["dispositivo_id"], official)["veredito"]
        except Exception:
            verdict = None
            k["falhas"] += 1
        latencies.append((clock() - start) * 1000)
        if verdict == "INCERTO":
            k["incertos"] += 1
        if verdict not in ("SUSTENTA", "NAO_SUSTENTA"):
            k["fn"] += actual
            continue
        predicted = verdict == "NAO_SUSTENTA"
        key = {(True, True): "vp", (True, False): "fp", (False, True): "fn"}.get(
            (predicted, actual), "vn"
        )
        k[key] += 1
    vp, fp, fn = k["vp"], k["fp"], k["fn"]
    decided = k["rotuladas"] - k["incertos"] - k["falhas"]
    return {
        **k,
        "precisao": vp / (vp + fp) if vp + fp else None,
        "recall": vp / (vp + fn) if vp + fn else None,
        "cobertura": decided / k["rotuladas"] if k["rotuladas"] else None,
        "latencia_p50_ms": percentile(latencies, 0.5),
        "latencia_p95_ms": percentile(latencies, 0.95),
    }


def report_md(r: Mapping[str, Any], date: str) -> str:
    """The readable report, in Portuguese like the other evaluation reports."""

    def pct(x: float | None) -> str:
        return "—" if x is None else f"{100 * x:.1f}%"

    def num(x: float | None, fmt: str) -> str:
        return "—" if x is None else format(x, fmt)

    return "\n".join(
        [
            f"# Experimento T8 (RN-408) — {date}",
            "",
            "Classe positiva: NAO_SUSTENTA (afirmação que o dispositivo não sustenta).",
            "",
            "| Medida | Valor |",
            "| --- | --- |",
            f"| Linhas rotuladas | {r['rotuladas']} |",
            f"| VP / FP / FN / VN | {r['vp']} / {r['fp']} / {r['fn']} / {r['vn']} |",
            f"| Precisão | {pct(r['precisao'])} |",
            f"| Recall | {pct(r['recall'])} |",
            f"| Cobertura (com veredito) | {pct(r['cobertura'])} |",
            f"| INCERTO | {r['incertos']} |",
            f"| Falhas do juiz | {r['falhas']} |",
            f"| Latência p50 / p95 | {num(r['latencia_p50_ms'], '.0f')} ms / "
            f"{num(r['latencia_p95_ms'], '.0f')} ms |",
            f"| Custo total | US$ {num(r.get('custo_usd'), '.4f')} |",
            "",
            "INCERTO ou falha sobre uma afirmação NAO_SUSTENTA conta como falso negativo.",
            "",
            "O veredito nunca muda o estado da citação nem aparece na interface (RN-408).",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - calls the provider
    from evaluation.baselines import RunMeter
    from ipsis.assembly import build_index, create_llm_client
    from ipsis.clock import today_in_brazil
    from ipsis.config import load_config
    from ipsis.environment import load_environment, prices_by_model, provider_key_env
    from ipsis.llm.judge import LLMJudge

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--rotulos", dest="labels", type=Path, default=LABELS, help="hand-labeled rows (JSONL)"
    )
    p.add_argument(
        "--saida", dest="output", type=Path, default=REPORTS_DIR, help="report directory"
    )
    a = p.parse_args(argv)
    config = load_config()
    if not config.t8_experimental:
        print("set IPSIS_T8_EXPERIMENTAL=1 (RN-408)")
        return 2
    environment = load_environment()
    key_env = provider_key_env(environment)
    if not os.environ.get(key_env):
        print(f"set {key_env}: the judge calls the provider")
        return 2
    if not a.labels.exists():
        print(f"{a.labels} does not exist: label the baselines sample first (RN-802)")
        return 2
    prices = prices_by_model(environment)
    if environment.llm_model not in prices:
        print("set IPSIS_LLM_PRECO_ENTRADA_USD_MTOK and IPSIS_LLM_PRECO_SAIDA_USD_MTOK (RN-706)")
        return 2
    meter = RunMeter(prices)
    judge = LLMJudge(create_llm_client(environment, extraction=False, meter=meter.record))
    index = build_index(environment.base_dir)
    r = evaluate_t8(read_rows(a.labels), judge, config, official_text=index.full_text)
    r["custo_usd"] = meter.total_usd
    date = today_in_brazil().isoformat()
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / f"t8-{date}.md").write_text(report_md(r, date), encoding="utf-8")
    print(
        f"labeled: {r['rotuladas']} · precision: {r['precisao']} · recall: {r['recall']} · "
        f"cost: US$ {meter.total_usd:.4f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
