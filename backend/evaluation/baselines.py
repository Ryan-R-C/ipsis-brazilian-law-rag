"""Baselines (RN-807): LLM alone, RAG without the validator and RAG with the validator.

The three versions answer the same questions (`evaluation/dados/perguntas.jsonl`). The text each
version would show is measured by the validator, rules only: how many citations do not check out
and how many of them would reach the user without a warning. It also measures latency and cost
per answer (RN-804). It writes `evaluation/relatorios/linhas_de_base-<date>.md`,
`linhas_de_base.json` and the T8 sample to label by hand (`t8_amostra-<date>.jsonl`, RN-408 and
RN-802).

It calls the real provider and costs money: it does not run in CI. It needs the provider key
(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `MOONSHOT_API_KEY`, per `IPSIS_LLM_PROVEDOR`) and, to
measure cost, the prices `IPSIS_LLM_PRECO_*_USD_MTOK` (variables in `.env.example`).

    uv run python -m evaluation.baselines --limite 5 --teto-usd 2
"""

import argparse
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from ipsis.domain import CitationState, ValidationResult
from ipsis.llm import Message, Prices, Usage
from ipsis.rag.assistant import Assistant, Final
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import claim_sentence

EVALUATION_DIR = Path(__file__).resolve().parent
QUESTIONS = EVALUATION_DIR / "dados" / "perguntas.jsonl"
REPORTS_DIR = EVALUATION_DIR / "relatorios"

E = CitationState
PROBLEM_STATES = (E.DIVERGENTE, E.CORRIGIDA)  # in the shown text, CORRIGIDA = a wrong citation

# The prompt of the LLM-alone version, in Portuguese like the other prompts (`llm/`).
ALONE_SYSTEM_PROMPT = """\
Você é um assistente de pesquisa sobre legislação federal brasileira. Responda à pergunta \
citando os dispositivos que a fundamentam.

Regras:
- Cite cada dispositivo na forma "art. N do SIGLA", "§ 1º do art. N do SIGLA" ou "inciso II do \
art. N do SIGLA", com as siglas CF, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA e LGPD.
- Ao transcrever texto de lei, ponha-o entre aspas.
- Responda em português, em texto corrido, sem títulos nem marcação."""


class Version(StrEnum):
    """The values are the version names in `linhas_de_base.json` and in the report."""

    LLM_ALONE = "LLM sozinho"
    RAG_WITHOUT_VALIDATOR = "RAG sem validador"
    RAG_WITH_VALIDATOR = "RAG com validador"


# The version tag in the T8 sample row IDs (data, kept from before the translation).
SAMPLE_ID_TAGS = {
    Version.LLM_ALONE: "llm_sozinho",
    Version.RAG_WITHOUT_VALIDATOR: "rag_sem_validador",
    Version.RAG_WITH_VALIDATOR: "rag_com_validador",
}


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    statute: str  # statute the answer should be in (stratification)
    question: str


# The JSONL keys of `dados/perguntas.jsonl` stay in Portuguese; the fields are in English.
QUESTION_KEYS = {"id": "id", "diploma": "statute", "pergunta": "question"}


def read_questions(path: Path) -> list[Question]:
    """An unknown key passes through unmapped, so the constructor refuses it."""
    with path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [Question(**{QUESTION_KEYS.get(k, k): v for k, v in r.items()}) for r in rows]


class RunMeter:
    """Adds up the cost of the calls (the LLM client's `Meter`). A model without a price leaves
    the cost unknown instead of counting zero."""

    def __init__(self, prices: Mapping[str, Prices]) -> None:
        self.prices = dict(prices)
        self.total_usd = 0.0
        self.missing_price = False  # in the current answer (the run resets it per answer)
        self.unknown_spending = False  # at any point in the run

    def record(self, model: str, usage: Usage) -> None:
        p = self.prices.get(model)
        if p is None:
            self.missing_price = self.unknown_spending = True
        else:
            self.total_usd += p.cost(usage)


@dataclass(slots=True)
class Measurement:
    version: Version
    question_id: str
    shown_text: str = ""
    results: tuple[ValidationResult, ...] = ()
    states: Counter[str] = field(default_factory=Counter)
    problems: int = 0
    unwarned: int = 0
    latency_ms: float = 0.0
    cost_usd: float | None = None
    failure: str | None = None


@dataclass(slots=True)
class BaselineRun:
    """The three versions use the same model, the same retrieval and the same validator."""

    assistant: Assistant
    meter: RunMeter
    clock: Callable[[], float] = time.perf_counter

    def _answer(self, version: Version, question: str) -> tuple[str, Counter[str]]:
        """The shown text and the spans the version flags to the user as DIVERGENTE."""
        if version is Version.LLM_ALONE:
            messages: list[Message] = [("user", question)]
            return "".join(self.assistant.model.generate(ALONE_SYSTEM_PROMPT, messages)), Counter()
        if version is Version.RAG_WITHOUT_VALIDATOR:
            return self.assistant.draft(question), Counter()
        final = next(e for e in self.assistant.answer(question) if isinstance(e, Final))
        v = final.result.checked
        flagged = Counter(r.citation.span for r in v.results if r.state is E.DIVERGENTE)
        return v.corrected_text, flagged

    def _measure(self, version: Version, question: Question) -> Measurement:
        m = Measurement(version, question.id)
        cost_before = self.meter.total_usd
        self.meter.missing_price = False
        start = self.clock()
        try:
            text, flagged = self._answer(version, question.question)
        except Exception as e:  # an answer that fails does not stop the run
            m.failure = type(e).__name__
            text, flagged = None, Counter()
        m.latency_ms = (self.clock() - start) * 1000
        if not self.meter.missing_price:
            m.cost_usd = self.meter.total_usd - cost_before
        if text is None:
            return m
        m.shown_text = text
        m.results = tuple(self.assistant.validator.validate_text(text))  # rules only
        for r in m.results:
            if r.state is E.REFERENCIA_GENERICA:
                continue
            m.states[r.state.name] += 1
            if r.state in PROBLEM_STATES:
                m.problems += 1
                if flagged[r.citation.span] > 0:
                    flagged[r.citation.span] -= 1
                else:
                    m.unwarned += 1
        return m

    def run(
        self,
        questions: Iterable[Question],
        versions: Iterable[Version] = tuple(Version),
        *,
        cap_usd: float | None = None,
    ) -> list[Measurement]:
        """Alternates the versions on each question. With `cap_usd`, no answer starts after the
        run's spending reaches the cap, nor after a usage without a price (unmeasured
        spending)."""
        versions = tuple(versions)
        measurements: list[Measurement] = []
        for q in questions:
            for v in versions:
                if cap_usd is not None and (
                    self.meter.total_usd >= cap_usd or self.meter.unknown_spending
                ):
                    return measurements
                measurements.append(self._measure(v, q))
        return measurements


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def summarize(measurements: list[Measurement]) -> dict[Version, dict[str, Any]]:
    """The keys are those of `linhas_de_base.json`."""
    out: dict[Version, dict[str, Any]] = {}
    for v in Version:
        all_ = [m for m in measurements if m.version is v]
        if not all_:
            continue
        ok = [m for m in all_ if m.failure is None]
        states: Counter[str] = Counter()
        for m in ok:
            states.update(m.states)
        citations = sum(states.values())
        costs = [m.cost_usd for m in all_]
        latencies = [m.latency_ms for m in ok]
        out[v] = {
            "respostas": len(ok),
            "falhas": len(all_) - len(ok),
            "respostas_sem_citacao": sum(not m.states for m in ok),
            "citacoes": citations,
            "por_estado": dict(sorted(states.items())),
            "problemas": sum(m.problems for m in ok),
            "sem_aviso": sum(m.unwarned for m in ok),
            "taxa_sem_aviso": sum(m.unwarned for m in ok) / citations if citations else None,
            "latencia_p50_ms": percentile(latencies, 0.5),
            "latencia_p95_ms": percentile(latencies, 0.95),
            "custo_medio_usd": (
                sum(c for c in costs if c is not None) / len(costs)
                if all(c is not None for c in costs)
                else None
            ),
        }
    return out


def _num(x: float | None, fmt: str) -> str:
    return "—" if x is None else format(x, fmt)


def report_md(r: Mapping[Version, Mapping[str, Any]], date: str, n_questions: int) -> str:
    """Numbers only: no generated answer goes into the report. The text is in Portuguese, like
    the other evaluation reports."""
    lines = [
        f"# Linhas de base (RN-807) — {date}",
        "",
        f"{n_questions} perguntas; as três versões usam o mesmo modelo.",
        "",
        "| Versão | Respostas | Falhas | Citações | Não conferem | Sem aviso | "
        "Sem aviso / citações | Latência p50 / p95 | Custo médio |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for v, x in r.items():
        lat = f"{_num(x['latencia_p50_ms'], '.0f')} ms / {_num(x['latencia_p95_ms'], '.0f')} ms"
        rate = _num(None if x["taxa_sem_aviso"] is None else 100 * x["taxa_sem_aviso"], ".1f")
        lines.append(
            f"| {v.value} | {x['respostas']} | {x['falhas']} | {x['citacoes']} | "
            f"{x['problemas']} | {x['sem_aviso']} | {rate}% | {lat} | "
            f"US$ {_num(x['custo_medio_usd'], '.4f')} |"
        )
    lines += ["", "## Estados no texto exibido", ""]
    for v, x in r.items():
        states = ", ".join(f"{k}: {n}" for k, n in x["por_estado"].items()) or "nenhuma citação"
        lines.append(
            f"- **{v.value}:** {states}; respostas sem citação: {x['respostas_sem_citacao']}."
        )
    lines += [
        "",
        "## Como ler",
        "",
        "- **Não conferem:** citações do texto exibido que o validador marca como DIVERGENTE "
        "ou CORRIGIDA. **Sem aviso:** as que chegariam ao usuário sem marca; no RAG com "
        "validador, as DIVERGENTE são marcadas e as corrigidas já saem trocadas.",
        "- A medida é feita pelo próprio validador (só regras), então mede o que ele reconhece. "
        "Uma medida independente depende das respostas rotuladas à mão (RN-802).",
        "- FORA_DA_BASE não é erro (RN-407). Número trocado sem texto entre aspas passa como "
        "CONFERIDA: é o T8, medido à parte na amostra rotulada (RN-408).",
        "- O LLM sozinho usa um prompt próprio (sem contexto); as duas versões de RAG usam o "
        "mesmo pedido.",
        "- Latência só das respostas sem falha; percentil pelo posto mais próximo (com poucas "
        "respostas, a p95 é o máximo). O custo médio divide o gasto por todas as respostas, "
        "com as que falharam.",
        "",
    ]
    return "\n".join(lines)


def t8_sample(measurements: list[Measurement], index: BaseIndex) -> list[dict[str, Any]]:
    """RN-408 and RN-802: the CONFERIDA citations of the shown text, with the claim sentence and
    the official text (from the base), for a person to label SUSTENTA or NAO_SUSTENTA. The row
    keys are those the labeled file keeps."""
    rows = []
    seen: set[tuple[str, str]] = set()  # the same claim, on the same provision, only once
    for m in measurements:
        for i, r in enumerate(m.results):
            if r.state is not E.CONFERIDA or r.provision_id is None:
                continue
            claim = claim_sentence(m.shown_text, r.citation).strip()
            no_words = not any(ch.isalnum() for ch in claim)
            if no_words or (r.provision_id, claim) in seen:
                continue
            seen.add((r.provision_id, claim))
            rows.append(
                {
                    "id": f"{m.question_id}-{SAMPLE_ID_TAGS[m.version]}-{i}",
                    "versao": m.version.value,
                    "pergunta_id": m.question_id,
                    "dispositivo_id": r.provision_id,
                    "afirmacao": claim,
                    "texto_oficial": index.full_text(r.provision_id),
                    "rotulo": None,
                }
            )
    return rows


def _build(meter: RunMeter) -> Assistant:  # pragma: no cover - calls the provider
    """A missing price for a model in use raises: the run's cap would not measure the
    spending."""
    from evaluation.run import BASE_DIR, LOOKUPS
    from ipsis.assembly import build_assistant, build_index, build_search, build_validator
    from ipsis.base.lexml import LexmlNormLookup, LexmlResolver, StoredLookup
    from ipsis.environment import load_environment, prices_by_model

    environment = load_environment()
    meter.prices.update(prices_by_model(environment))
    missing = {environment.llm_model, environment.llm_extraction_model} - meter.prices.keys()
    if missing:
        raise RuntimeError(f"no price for {sorted(missing)}: set IPSIS_LLM_PRECO_*_USD_MTOK")
    index = build_index(BASE_DIR)
    search = build_search(index, environment)
    lookup = LexmlNormLookup(StoredLookup(LOOKUPS, LexmlResolver()))
    validator = build_validator(index, lookup, search=search)
    return build_assistant(environment, validator, search, meter.record)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - calls the provider
    from ipsis.clock import today_in_brazil

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--perguntas", dest="questions", type=Path, default=QUESTIONS, help="questions (JSONL)"
    )
    p.add_argument(
        "--saida", dest="output", type=Path, default=REPORTS_DIR, help="report directory"
    )
    p.add_argument("--limite", dest="limit", type=int, help="only the first N questions")
    p.add_argument(
        "--teto-usd",
        dest="cap_usd",
        type=float,
        required=True,
        help="required: no answer starts after this spending",
    )
    a = p.parse_args(argv)
    from ipsis.environment import load_environment, provider_key_env

    key_env = provider_key_env(load_environment())
    if not os.environ.get(key_env):
        print(f"set {key_env}: the baselines call the provider")
        return 2

    meter = RunMeter({})
    assistant = _build(meter)
    questions = read_questions(a.questions)[: a.limit]
    measurements = BaselineRun(assistant, meter).run(questions, cap_usd=a.cap_usd)
    r = summarize(measurements)
    date = today_in_brazil().isoformat()
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / f"linhas_de_base-{date}.md").write_text(
        report_md(r, date, len(questions)), encoding="utf-8"
    )
    (a.output / "linhas_de_base.json").write_text(
        json.dumps({v.value: x for v, x in r.items()}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    sample = t8_sample(measurements, assistant.validator.index)
    with (a.output / f"t8_amostra-{date}.jsonl").open("w", encoding="utf-8") as f:
        for row in sample:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    for v, x in r.items():
        print(
            f"{v.value}: {x['citacoes']} citations, {x['problemas']} do not check out, "
            f"{x['sem_aviso']} without a warning"
        )
    print(f"run spending: US$ {meter.total_usd:.4f}; T8 sample: {len(sample)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
