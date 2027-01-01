"""The pieces moved by the layering refactor: RN-101 order, RN-607 count, LexML memo (RN-402,
step 1) and the composition root."""

from datetime import date
from pathlib import Path
from typing import Any

from ipsis import assembly
from ipsis.api import main as api_main
from ipsis.api.main import ApiContext
from ipsis.assembly import build_validator, create_llm_client, norm_lookup
from ipsis.base.lexml import MemoizedNormLookup, NoNormLookup
from ipsis.base.rn_statutes import REPEALED_STATUTES, RN_101_ORDER
from ipsis.config import Config
from ipsis.domain import CitationState, StatuteType
from ipsis.environment import Environment, load_environment, prices_by_model
from ipsis.llm import AnthropicClient, Prices, Usage
from ipsis.validator.corrections import count_by_state
from ipsis.validator.index import BaseIndex


def test_rn101_order_lists_the_ten_statutes_in_force_in_table_order() -> None:
    """RN-402, step 1e: candidates follow the RN-101 table; reordering `DIPLOMAS_RN` would
    silently change which ones fit in `max_candidates`."""
    expected = ("CF", "CC", "CPC", "CP", "CPP", "CLT", "CDC", "CTN", "ECA", "LGPD")
    assert expected == RN_101_ORDER
    assert not set(RN_101_ORDER) & REPEALED_STATUTES


def test_rn607_count_has_every_state() -> None:
    assert count_by_state(()) == dict.fromkeys(CitationState, 0)


class _Lookup:
    def __init__(self, answers: list[bool | None]) -> None:
        self.answers, self.calls = answers, 0

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None:
        self.calls += 1
        return self.answers.pop(0)


def test_rn402_1c_inconclusive_answer_is_asked_again_and_conclusive_is_kept() -> None:
    inner = _Lookup([None, True])
    memo = MemoizedNormLookup(inner)
    assert memo.exists(StatuteType.LAW, 1, 2000) is None
    assert memo.exists(StatuteType.LAW, 1, 2000) is True
    assert memo.exists(StatuteType.LAW, 1, 2000) is True
    assert inner.calls == 2


def test_lexml_turned_off_is_always_inconclusive() -> None:
    lookup = norm_lookup(Environment("Anthropic", query_lexml=False))
    assert isinstance(lookup, NoNormLookup)
    assert lookup.exists(StatuteType.LAW, 1, 2000) is None


def test_assembly_builds_the_validator_and_the_provider_client(base_index: BaseIndex) -> None:
    validator = build_validator(base_index, NoNormLookup())
    assert validator.index.statutes
    client = create_llm_client(Environment("Anthropic"), extraction=True, meter=lambda m, u: None)
    assert isinstance(client, AnthropicClient)


def test_rn706_build_api_wires_one_meter_and_the_ceiling(tmp_path: Path, monkeypatch: Any) -> None:
    """Generation and extraction report to the same cost control; the assistant asks it whether
    the LLM is available; the API context reuses the assistant's extractor."""
    import ipsis.api.main as api_main
    from ipsis.assembly import build_api
    from ipsis.clock import today_in_brazil

    captured: list[Any] = []
    monkeypatch.setattr(api_main, "create_app", lambda ctx: captured.append(ctx) or ctx)
    env = Environment(
        "Anthropic",
        use_embeddings=False,
        query_lexml=False,
        cost_path=tmp_path / "c.sqlite",
        reports_path=tmp_path / "r.sqlite",
        cache_dir=tmp_path / "cache",
    )
    build_api(env)
    (ctx,) = captured
    assistant = ctx.assistant
    assert ctx.extractor is assistant.extractor
    assert assistant.llm_available == ctx.cost.available
    assert assistant.model._meter == ctx.cost.record
    assert assistant.extractor.model._meter == ctx.cost.record
    assert ctx.validator.search is assistant.retriever
    assert isinstance(ctx.validator.lookup, NoNormLookup)
    assert ctx.today is today_in_brazil


def test_rn706_price_variables_are_read() -> None:
    env = load_environment(
        {
            "IPSIS_LLM_PROVEDOR": "Anthropic",
            "IPSIS_LLM_MODELO_EXTRACAO": "outro",
            "IPSIS_LLM_PRECO_ENTRADA_USD_MTOK": "1",
            "IPSIS_LLM_PRECO_SAIDA_USD_MTOK": "2",
            "IPSIS_LLM_PRECO_EXTRACAO_ENTRADA_USD_MTOK": "3",
            "IPSIS_LLM_PRECO_EXTRACAO_SAIDA_USD_MTOK": "4",
        }
    )
    assert (
        env.input_price_usd_mtok,
        env.output_price_usd_mtok,
        env.extraction_input_price_usd_mtok,
        env.extraction_output_price_usd_mtok,
    ) == (1, 2, 3, 4)
    assert set(prices_by_model(env)) == {env.llm_model, "outro"}


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


def _built_context(
    tmp_path: Path, monkeypatch: Any, config: Config, base_index: BaseIndex, **environment: Any
) -> ApiContext:
    """The context `build_api` wires, with no network, no embeddings and no provider call. The
    index is the session one, which `build_api` only reads."""
    captured: list[ApiContext] = []
    monkeypatch.setattr(api_main, "create_app", lambda ctx: captured.append(ctx) or ctx)
    monkeypatch.setattr(assembly, "build_index", lambda _: base_index)
    env = Environment(
        "Anthropic",
        llm_model="modelo",
        use_embeddings=False,
        query_lexml=False,
        cost_path=tmp_path / "c.sqlite",
        reports_path=tmp_path / "r.sqlite",
        cache_dir=tmp_path / "cache",
        input_price_usd_mtok=1.0,
        output_price_usd_mtok=2.0,
        **environment,
    )
    assembly.build_api(env, config)
    (ctx,) = captured
    return ctx


def test_rn704_rn706_build_api_uses_the_configured_limit_and_cap(
    tmp_path: Path, monkeypatch: Any, base_index: BaseIndex
) -> None:
    """RN-704 and RN-706: `LIMITE_REQUISICOES_POR_IP_DIA` and `TETO_CUSTO_MENSAL_USD` are the
    configured parameters."""
    config = Config(max_requests_per_ip_per_day=1, monthly_cost_cap_usd=10.0)
    ctx = _built_context(tmp_path, monkeypatch, config, base_index, llm_extraction_model="modelo")
    assert ctx.limit.register("1.1.1.1") and not ctx.limit.register("1.1.1.1")
    assert ctx.cost is not None and ctx.cost.available()
    ctx.cost.record("modelo", Usage(10_000_000, 0))  # 10 dollars
    assert not ctx.cost.available()


def test_rn706_build_api_extraction_model_without_price_keeps_the_llm_off(
    tmp_path: Path, monkeypatch: Any, base_index: BaseIndex
) -> None:
    """RN-706; CLAUDE.md: "no cap or no price → rules only, with Perguntar turned off". The
    price of the generation model is not the price of another extraction model."""
    config = Config(monthly_cost_cap_usd=10.0)
    ctx = _built_context(tmp_path, monkeypatch, config, base_index, llm_extraction_model="outro")
    assert ctx.cost is not None and not ctx.cost.available()


def test_rn706_build_api_counts_the_month_by_the_date_in_brazil(
    tmp_path: Path, monkeypatch: Any, base_index: BaseIndex
) -> None:
    """RN-706; CLAUDE.md: the date is the one in Brazil's time zone (`clock.py`)."""
    day = [date(2001, 1, 31)]
    monkeypatch.setattr(assembly, "today_in_brazil", lambda: day[0])
    config = Config(monthly_cost_cap_usd=10.0)
    ctx = _built_context(tmp_path, monkeypatch, config, base_index, llm_extraction_model="modelo")
    assert ctx.cost is not None
    ctx.cost.record("modelo", Usage(10_000_000, 0))  # 10 dollars
    assert not ctx.cost.available()
    day[0] = date(2001, 2, 1)
    assert ctx.cost.available()


def test_rn704_build_api_turns_the_ip_day_by_the_date_in_brazil(
    tmp_path: Path, monkeypatch: Any, base_index: BaseIndex
) -> None:
    """RN-704: "até `LIMITE_REQUISICOES_POR_IP_DIA` requisições por dia". The day follows
    Brazil's time zone, a stage 6 decision (`docs/memoria/etapa-6.md`)."""
    day = [date(2001, 1, 31)]
    monkeypatch.setattr(assembly, "today_in_brazil", lambda: day[0])
    config = Config(max_requests_per_ip_per_day=1)
    ctx = _built_context(tmp_path, monkeypatch, config, base_index)
    assert ctx.limit.register("1.1.1.1")
    assert not ctx.limit.register("1.1.1.1")
    day[0] = date(2001, 2, 1)
    assert ctx.limit.register("1.1.1.1")


def test_rn706_input_and_output_prices_go_to_their_own_side() -> None:
    """RN-706: the cap is on the cost in dollars; `.env.example` gives one price for the input
    and one for the output, for each model."""
    env = Environment(
        "Anthropic",
        llm_model="modelo",
        llm_extraction_model="outro",
        input_price_usd_mtok=1.0,
        output_price_usd_mtok=2.0,
        extraction_input_price_usd_mtok=3.0,
        extraction_output_price_usd_mtok=4.0,
    )
    assert prices_by_model(env) == {"modelo": Prices(1.0, 2.0), "outro": Prices(3.0, 4.0)}
