"""The pieces moved by the layering refactor: RN-101 order, RN-607 count, LexML memo (RN-402,
step 1) and the composition root."""

from ipsis.assembly import build_validator, create_llm_client, norm_lookup
from ipsis.base.diplomas_rn import DIPLOMAS_REVOGADOS, RN_101_ORDER
from ipsis.base.lexml import MemoizedNormLookup, NoNormLookup
from ipsis.dominio import EstadoCitacao, TipoDiploma
from ipsis.environment import Environment
from ipsis.llm import ClienteAnthropic
from ipsis.validador.aplicacao import count_by_state

from .conftest import DIR_BASE


def test_rn101_order_lists_the_ten_statutes_in_force() -> None:
    assert len(RN_101_ORDER) == 10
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
