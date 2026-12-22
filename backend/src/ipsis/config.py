"""Configurable parameters of RN section 12.

Each parameter can be overridden by the environment variable `IPSIS_<NAME>`, where `<NAME>` is
the parameter's name in RN section 12 (`RN_NAMES`). The defaults are the specification's initial
values.
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from typing import Any

ENV_PREFIX = "IPSIS_"


@dataclass(frozen=True, slots=True)
class Config:
    """RN section 12."""

    update_interval_days: int = 7  # RN-109
    max_range: int = 20  # RN-203
    min_quoted_text_words: int = 5  # RN-404
    t5_similarity_threshold: float = 0.6  # RN-402
    max_candidates: int = 3  # RN-405
    recent_amendment_days: int = 365  # RN-402
    t8_experimental: bool = False  # RN-408
    max_regenerations: int = 1  # RN-504
    max_requests_per_ip_per_day: int = 20  # RN-704
    max_input_characters: int = 10_000  # RN-704
    monthly_cost_cap_usd: float | None = None  # RN-706 ("a definir")
    min_cases_per_type: int = 20  # RN-802
    wrongful_correction_limit: float = 0.0  # RN-805 (rate)


# Field → parameter name in RN section 12, which also names the `IPSIS_*` variable.
RN_NAMES: dict[str, str] = {
    "update_interval_days": "INTERVALO_ATUALIZACAO_DIAS",
    "max_range": "MAX_INTERVALO",
    "min_quoted_text_words": "MIN_PALAVRAS_TEXTO_CITADO",
    "t5_similarity_threshold": "LIMIAR_SIMILARIDADE_T5",
    "max_candidates": "MAX_CANDIDATOS",
    "recent_amendment_days": "DIAS_ALTERACAO_RECENTE",
    "t8_experimental": "T8_EXPERIMENTAL",
    "max_regenerations": "MAX_REGENERACOES",
    "max_requests_per_ip_per_day": "LIMITE_REQUISICOES_POR_IP_DIA",
    "max_input_characters": "LIMITE_CARACTERES_ENTRADA",
    "monthly_cost_cap_usd": "TETO_CUSTO_MENSAL_USD",
    "min_cases_per_type": "MIN_CASOS_POR_TIPO",
    "wrongful_correction_limit": "LIMITE_CORRECAO_INDEVIDA",
}


def _boolean(value: str) -> bool:
    v = value.strip().lower()
    if v in {"1", "true", "verdadeiro", "sim"}:
        return True
    if v in {"0", "false", "falso", "nao", "não"}:
        return False
    raise ValueError(f"valor booleano inválido: {value!r}")


_CONVERTERS: dict[object, Callable[[str], Any]] = {
    int: int,
    float: float,
    bool: _boolean,
    float | None: float,
}


def load_config(environment: Mapping[str, str] | None = None) -> Config:
    """Builds the configuration from the environment (RN section 12). An empty variable keeps
    the default; an invalid value raises ValueError."""
    env = os.environ if environment is None else environment
    values: dict[str, Any] = {}
    for f in fields(Config):
        name = ENV_PREFIX + RN_NAMES[f.name]
        raw = env.get(name)
        if raw is None or not raw.strip():
            continue  # empty, as in `.env.example`: the variable is left unset
        converter = _CONVERTERS[f.type]
        try:
            values[f.name] = converter(raw)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from e
    return Config(**values)
