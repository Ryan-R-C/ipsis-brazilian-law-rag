"""A test-set case with its gold label (RN-801)."""

import json
from dataclasses import dataclass, field, fields
from enum import StrEnum
from pathlib import Path
from typing import Any

from ipsis.domain import CitationState, ErrorType

NONEXISTENT = "inexistente"  # RN-801: the correct provision does not exist


class CaseSource(StrEnum):
    """RN-802: the three sources of the test set."""

    INJECTED = "INJETADO"
    LLM_LABELED = "LLM_ROTULADO"
    SANCTIONED_FILING = "PECA_SANCIONADA"


class Transformation(StrEnum):
    """RN-803: the transformation the generator applied (or none, for correct citations)."""

    CORRECT = "CORRETA"
    FORA_DA_BASE = "FORA_DA_BASE"
    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    T5_LIGHT = "T5_LEVE"
    T5_HEAVY = "T5_PESADA"
    T6 = "T6"
    T7 = "T7"
    T9 = "T9"
    # Traps: cases where an "eager" validator would correct without support in RN-402.
    CORRECT_REPEATED_QUOTE = "CORRETA_TRECHO_REPETIDO"  # step 5a comes before 5b
    TRAP_AMBIGUOUS = "ARMADILHA_AMBIGUO"  # RN-406: quoted text in two or more provisions
    TRAP_BLOCK = "ARMADILHA_BLOCO"  # RN-402 v1.4: quoted text also in an amendment block
    TRAP_SHORT = "ARMADILHA_CURTO"  # RN-404: short quoted text does not search elsewhere


@dataclass(frozen=True, slots=True)
class GoldCitation:
    """RN-801: the gold label of one citation in the case."""

    start: int
    end: int
    span: str
    quoted_text: str | None
    # ID of the correct provision; NONEXISTENT; or None when it does not apply (FORA_DA_BASE).
    correct_provision: str | None
    state: CitationState
    errors: tuple[ErrorType, ...] = ()
    # Informative: the ID the written citation points to (may not exist in the base).
    cited_provision: str | None = None


@dataclass(frozen=True, slots=True)
class Case:
    """A test-set paragraph and the gold label of each citation in it."""

    id: str
    source: CaseSource
    text: str
    citations: tuple[GoldCitation, ...]
    transformation: Transformation | None = None
    origin: str | None = None  # provision the transformation started from (RN-803)
    evidence: dict[str, Any] | None = field(default=None)  # e.g. the LexML lookup (T1)

    @property
    def correct(self) -> bool:
        """A case without any error in the gold label (RN-802)."""
        return all(not c.errors for c in self.citations)


# The JSONL keys of `dados/` (RN-801) stay in Portuguese; the fields are in English.
CASE_KEYS = {
    "id": "id",
    "source": "fonte",
    "text": "texto",
    "citations": "citacoes",
    "transformation": "transformacao",
    "origin": "origem",
    "evidence": "evidencia",
}
GOLD_KEYS = {
    "start": "inicio",
    "end": "fim",
    "span": "trecho",
    "quoted_text": "texto_citado",
    "correct_provision": "dispositivo_correto",
    "state": "estado",
    "errors": "erros",
    "cited_provision": "dispositivo_citado",
}


def _gold_to_dict(c: GoldCitation) -> dict[str, Any]:
    d = {GOLD_KEYS[f.name]: getattr(c, f.name) for f in fields(c)}
    d["erros"] = list(c.errors)
    return d


def case_to_dict(case: Case) -> dict[str, Any]:
    d = {CASE_KEYS[f.name]: getattr(case, f.name) for f in fields(case)}
    d["citacoes"] = [_gold_to_dict(c) for c in case.citations]
    return d


def case_from_dict(d: dict[str, Any]) -> Case:
    return Case(
        id=d["id"],
        source=CaseSource(d["fonte"]),
        text=d["texto"],
        citations=tuple(
            GoldCitation(
                start=c["inicio"],
                end=c["fim"],
                span=c["trecho"],
                quoted_text=c["texto_citado"],
                correct_provision=c["dispositivo_correto"],
                state=CitationState(c["estado"]),
                errors=tuple(ErrorType(e) for e in c["erros"]),
                cited_provision=c.get("dispositivo_citado"),
            )
            for c in d["citacoes"]
        ),
        transformation=Transformation(d["transformacao"]) if d.get("transformacao") else None,
        origin=d.get("origem"),
        evidence=d.get("evidencia"),
    )


def serialize(cases: list[Case]) -> str:
    return "".join(
        json.dumps(case_to_dict(c), ensure_ascii=False, sort_keys=True) + "\n" for c in cases
    )


def write_cases(path: Path, cases: list[Case]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialize(cases), encoding="utf-8")


def read_cases(path: Path) -> list[Case]:
    with path.open(encoding="utf-8") as f:
        return [case_from_dict(json.loads(line)) for line in f if line.strip()]
