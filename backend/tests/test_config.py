"""RN section 12 parameters."""

import re
from dataclasses import fields
from pathlib import Path

import pytest

from ipsis.config import ENV_PREFIX, RN_NAMES, Config, load_config
from ipsis.environment import load_environment


def test_rn12_initial_values_from_the_specification() -> None:
    c = load_config({})
    assert c.update_interval_days == 7
    assert c.max_range == 20
    assert c.min_quoted_text_words == 5
    assert c.t5_similarity_threshold == 0.6
    assert c.max_candidates == 3
    assert c.recent_amendment_days == 365
    assert c.t8_experimental is False
    assert c.max_regenerations == 1
    assert c.max_requests_per_ip_per_day == 20
    assert c.max_input_characters == 10_000
    assert c.monthly_cost_cap_usd is None  # "a definir" (to be defined)
    assert c.min_cases_per_type == 20
    assert c.wrongful_correction_limit == 0


def test_rn12_environment_variable_overrides() -> None:
    c = load_config(
        {
            "IPSIS_MAX_CANDIDATOS": "5",
            "IPSIS_T8_EXPERIMENTAL": "true",
            "IPSIS_TETO_CUSTO_MENSAL_USD": "10.5",
        }
    )
    assert c.max_candidates == 5
    assert c.t8_experimental is True
    assert c.monthly_cost_cap_usd == 10.5


def test_rn12_invalid_value_fails_loudly() -> None:
    with pytest.raises(ValueError):
        load_config({"IPSIS_MAX_CANDIDATOS": "três"})


def test_rn706_empty_variable_counts_as_unset() -> None:
    """`.env.example` ships `IPSIS_TETO_CUSTO_MENSAL_USD=` empty: no ceiling yet ("a definir"),
    so the Perguntar mode stays off. An empty value is the variable left unset, not an error."""
    assert load_config({"IPSIS_TETO_CUSTO_MENSAL_USD": ""}).monthly_cost_cap_usd is None
    assert load_config({"IPSIS_MAX_CANDIDATOS": "  "}).max_candidates == 3


def test_rn12_env_example_loads_as_is() -> None:
    """Copying `.env.example` to `.env` and exporting it must give a configuration that loads."""
    example = Path(__file__).parents[2] / ".env.example"
    env = dict(
        line.split("=", 1)
        for line in example.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )
    assert "IPSIS_TETO_CUSTO_MENSAL_USD" in env
    assert load_config(env).monthly_cost_cap_usd is None
    assert load_environment(env).llm_provider == env["IPSIS_LLM_PROVEDOR"]


def test_rn12_immutable_config() -> None:
    c = load_config({})
    assert isinstance(c, Config)
    with pytest.raises(AttributeError):
        c.max_candidates = 9  # type: ignore[misc]


def test_rn805_wrongful_correction_limit_accepts_rate() -> None:
    assert load_config({"IPSIS_LIMITE_CORRECAO_INDEVIDA": "0.01"}).wrongful_correction_limit == 0.01


def test_rn12_every_field_maps_to_a_parameter_of_the_rn_table() -> None:
    """The fields are in English; the `IPSIS_*` variables keep the names of RN section 12."""
    rn = (Path(__file__).parents[2] / "docs" / "regras-de-negocio.md").read_text()
    section = rn.split("## 12. Parâmetros", 1)[1].split("\n## ", 1)[0]
    table = set(re.findall(r"^\| `([A-Z0-9_]+)` \|", section, flags=re.M))
    assert set(RN_NAMES) == {f.name for f in fields(Config)}
    assert set(RN_NAMES.values()) == table


def test_rn12_each_variable_sets_its_own_field() -> None:
    defaults = load_config({})
    for field_name, rn_name in RN_NAMES.items():
        value = getattr(defaults, field_name)
        raw = "true" if value is False else "7" if value is None else str(value * 2 + 1)
        c = load_config({ENV_PREFIX + rn_name: raw})
        assert getattr(c, field_name) != value, rn_name
        changed = {
            f.name for f in fields(Config) if getattr(c, f.name) != getattr(defaults, f.name)
        }
        assert changed == {field_name}, rn_name
