"""The pieces moved by the layering refactor: RN-101 order, RN-607 count, LexML memo (RN-402,
step 1) and the composition root."""

from pathlib import Path
from typing import Any

from ipsis.assembly import build_validator, create_llm_client, norm_lookup
from ipsis.base.diplomas_rn import DIPLOMAS_REVOGADOS, RN_101_ORDER
from ipsis.base.lexml import MemoizedNormLookup, NoNormLookup
from ipsis.dominio import EstadoCitacao, TipoDiploma
from ipsis.environment import Environment, load_environment, prices_by_model
from ipsis.llm import ClienteAnthropic
from ipsis.validador.aplicacao import count_by_state

from .conftest import DIR_BASE


def test_rn101_order_lists_the_ten_statutes_in_force_in_table_order() -> None:
    """RN-402, step 1e: candidates follow the RN-101 table; reordering `DIPLOMAS_RN` would
    silently change which ones fit in `max_candidatos`."""
    expected = ("CF", "CC", "CPC", "CP", "CPP", "CLT", "CDC", "CTN", "ECA", "LGPD")
    assert expected == RN_101_ORDER
    assert not set(RN_101_ORDER) & DIPLOMAS_REVOGADOS


def test_rn607_count_has_every_state() -> None:
    assert count_by_state(()) == dict.fromkeys(EstadoCitacao, 0)


class _Lookup:
    def __init__(self, answers: list[bool | None]) -> None:
        self.answers, self.calls = answers, 0

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        self.calls += 1
        return self.answers.pop(0)


def test_rn402_1c_inconclusive_answer_is_asked_again_and_conclusive_is_kept() -> None:
    inner = _Lookup([None, True])
    memo = MemoizedNormLookup(inner)
    assert memo.existe(TipoDiploma.LEI, 1, 2000) is None
    assert memo.existe(TipoDiploma.LEI, 1, 2000) is True
    assert memo.existe(TipoDiploma.LEI, 1, 2000) is True
    assert inner.calls == 2


def test_lexml_turned_off_is_always_inconclusive() -> None:
    lookup = norm_lookup(Environment("Anthropic", query_lexml=False))
    assert isinstance(lookup, NoNormLookup)
    assert lookup.existe(TipoDiploma.LEI, 1, 2000) is None


def test_assembly_builds_the_validator_and_the_provider_client() -> None:
    from ipsis.assembly import build_index

    validator = build_validator(build_index(DIR_BASE), NoNormLookup())
    assert validator.indice.diplomas
    client = create_llm_client(Environment("Anthropic"), extraction=True, meter=lambda m, u: None)
    assert isinstance(client, ClienteAnthropic)


def test_rn706_build_api_wires_one_meter_and_the_ceiling(tmp_path: Path, monkeypatch: Any) -> None:
    """Generation and extraction report to the same cost control; the assistant asks it whether
    the LLM is available; the API context reuses the assistant's extractor."""
    import ipsis.api.main as api_main
    from ipsis.assembly import build_api
    from ipsis.clock import today_in_brazil

    captured: list[Any] = []
    monkeypatch.setattr(api_main, "criar_app", lambda ctx: captured.append(ctx) or ctx)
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
    assistant = ctx.assistente
    assert ctx.extrator is assistant.extrator
    assert assistant.llm_disponivel == ctx.custo.disponivel
    assert assistant.modelo._medidor == ctx.custo.registrar
    assert assistant.extrator.modelo._medidor == ctx.custo.registrar
    assert ctx.validador.busca is assistant.recuperador
    assert isinstance(ctx.validador.consulta, NoNormLookup)
    assert ctx.hoje is today_in_brazil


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
