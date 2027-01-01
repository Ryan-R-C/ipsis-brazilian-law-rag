"""RN-402, step 1: the validator asks LexML whether a norm outside the base exists, for every
type a citation can name by type + number + year (law, complementary law, decree-law).

The titles are synthetic, in the format of the resolver's pages (made-up numbers), except in
the test that reads the resolver's real answers stored for RN-107.
"""

import json
from datetime import date
from pathlib import Path

import pytest

from ipsis.assembly import build_validator
from ipsis.base.lexml import (
    STATUTE_URNS,
    LexmlAnswer,
    LexmlNormLookup,
    MemoizedNormLookup,
    MissingLookup,
    StoredLookup,
    interpret,
    statute_urn,
)
from ipsis.domain import StatuteType
from ipsis.validator.index import BaseIndex

TODAY = date(2026, 12, 1)
NOT_FOUND_PAGE = "<title>Resolver de URN :: urn não encontrada</title>"


def _page(title: str) -> str:
    return f"<title>{title} - x</title>"


@pytest.mark.parametrize(
    ("type_", "title"),
    [
        (StatuteType.COMPLEMENTARY_LAW, "Lei Complementar nº 2.024, de 7 de Janeiro de 1975"),
        (StatuteType.DECREE_LAW, "Decreto-Lei nº 9.876, de 30 de Setembro de 1943"),
        (StatuteType.LAW, "Lei nº 99.874, de 20 de Setembro de 2019"),
    ],
)
def test_rn402_1a_title_of_the_same_type_proves_existence(type_: StatuteType, title: str) -> None:
    number = int(title.split("nº ")[1].split(",")[0].replace(".", ""))
    year = int(title.rsplit(" ", 1)[1])
    assert interpret("u", number, year, _page(title), TODAY, type_).exists is True


@pytest.mark.parametrize("type_", [StatuteType.COMPLEMENTARY_LAW, StatuteType.DECREE_LAW])
def test_rn402_1b_urn_not_found_proves_nonexistence(type_: StatuteType) -> None:
    assert interpret("u", 2024, 1975, NOT_FOUND_PAGE, TODAY, type_).exists is False


@pytest.mark.parametrize(
    ("type_", "title"),
    [
        # the number and the year match, but the title names another type of norm
        (StatuteType.COMPLEMENTARY_LAW, "Lei nº 2.024, de 7 de Janeiro de 1975"),
        (StatuteType.LAW, "Lei Complementar nº 2.024, de 7 de Janeiro de 1975"),
        (StatuteType.DECREE_LAW, "Decreto nº 2.024, de 7 de Janeiro de 1975"),
        # the type matches, the year does not
        (StatuteType.DECREE_LAW, "Decreto-Lei nº 2.024, de 7 de Janeiro de 1976"),
    ],
)
def test_rn402_1_title_of_another_norm_is_not_conclusive(type_: StatuteType, title: str) -> None:
    assert interpret("u", 2024, 1975, _page(title), TODAY, type_).exists is None


@pytest.mark.parametrize("type_", list(STATUTE_URNS))
def test_rn402_1_number_prefix_is_not_conclusive(type_: StatuteType) -> None:
    """ "nº 2" must not match "nº 2.024": a prefix followed by the thousands dot."""
    name = {"lei": "Lei", "lei.complementar": "Lei Complementar", "decreto.lei": "Decreto-Lei"}
    title = f"{name[STATUTE_URNS[type_][0]]} nº 2.024, de 7 de Janeiro de 1975"
    assert interpret("u", 2, 1975, _page(title), TODAY, type_).exists is None


STORED_ANSWERS = Path(__file__).parents[2] / "dados" / "fontes" / "lexml" / "datas_normas.json"
URN_TYPES = {urn_type: t for t, (urn_type, _) in STATUTE_URNS.items()}


def test_rn402_1a_stored_resolver_titles_of_complementary_and_decree_laws_prove_existence() -> None:
    """The resolver's real answers stored for RN-107: every complementary law and decree-law
    title is read as existing, for its own URN. Read from the file, never typed."""
    stored = json.loads(STORED_ANSWERS.read_text(encoding="utf-8"))
    checked = 0
    for urn, answer in stored.items():
        urn_type, rest = urn.removeprefix("urn:lex:br:federal:").split(":")
        if urn_type not in ("lei.complementar", "decreto.lei"):
            continue
        year, number = rest.split(";")
        type_ = URN_TYPES[urn_type]
        page = f"<title>{answer['titulo']}</title>"
        assert statute_urn(type_, int(number), int(year)) == urn
        assert interpret(urn, int(number), int(year), page, TODAY, type_).exists is True, urn
        checked += 1
    assert checked >= 20


class _FakeResolver:
    """Records the URNs asked; answers that the norm exists."""

    def __init__(self, fail: bool = False) -> None:
        self.urns: list[str] = []
        self.fail = fail

    def query_norm(self, type_: StatuteType, number: int, year: int) -> LexmlAnswer:
        if self.fail:
            raise RuntimeError("resolver down")
        urn = statute_urn(type_, number, year)
        self.urns.append(urn)
        return LexmlAnswer(urn, True, "título", TODAY)


def test_rn402_1_each_type_is_looked_up_by_its_own_urn() -> None:
    resolver = _FakeResolver()
    lookup = LexmlNormLookup(resolver)
    assert lookup.exists(StatuteType.LAW, 9999, 2020) is True
    assert lookup.exists(StatuteType.COMPLEMENTARY_LAW, 99, 2020) is True
    assert lookup.exists(StatuteType.DECREE_LAW, 9999, 1940) is True
    assert resolver.urns == [
        "urn:lex:br:federal:lei:2020;9999",
        "urn:lex:br:federal:lei.complementar:2020;99",
        "urn:lex:br:federal:decreto.lei:1940;9999",
    ]


def test_rn402_1c_a_type_without_urn_is_not_looked_up() -> None:
    resolver = _FakeResolver()
    assert LexmlNormLookup(resolver).exists(StatuteType.CONSTITUTION, 1, 1988) is None
    assert resolver.urns == []


def test_rn402_1c_failed_lookup_of_a_decree_law_is_inconclusive() -> None:
    lookup = LexmlNormLookup(_FakeResolver(fail=True))
    assert lookup.exists(StatuteType.DECREE_LAW, 9999, 1940) is None


class _AnswerResolver:
    """Answers `exists` for every norm, as the resolver would."""

    def __init__(self, exists: bool | None) -> None:
        self.exists = exists

    def query_norm(self, type_: StatuteType, number: int, year: int) -> LexmlAnswer:
        return LexmlAnswer(statute_urn(type_, number, year), self.exists, "título", TODAY)


@pytest.mark.parametrize(
    ("written", "exists", "state", "errors", "warnings"),
    [
        ("art. 3º da Lei Complementar nº 999, de 2020", True, "FORA_DA_BASE", [], []),
        ("art. 3º da Lei Complementar nº 999, de 2020", False, "DIVERGENTE", ["T1"], []),
        ("art. 3º do Decreto-Lei nº 9.999, de 1940", False, "DIVERGENTE", ["T1"], []),
        (
            "art. 3º do Decreto-Lei nº 9.999, de 1940",
            None,
            "FORA_DA_BASE",
            [],
            ["VERIFICACAO_INCOMPLETA"],
        ),
    ],
)
def test_rn402_1_complementary_and_decree_laws_reach_the_validator(
    base_index: BaseIndex,
    written: str,
    exists: bool | None,
    state: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Before, these types always fell into step 1c (FORA_DA_BASE with VERIFICACAO_INCOMPLETA),
    whatever LexML said. Made-up numbers, no law text."""
    validator = build_validator(base_index, LexmlNormLookup(_AnswerResolver(exists)))
    [r] = validator.validate_text(f"Conforme o {written}, vale a regra.")
    assert r.state.value == state
    assert [e.value for e in r.errors] == errors
    assert [w.value for w in r.warnings] == warnings


class _LawOnlyNetwork:
    """A network that only knows `query_law`, like the generator's fake."""

    def query_law(self, number: int, year: int) -> LexmlAnswer:
        return LexmlAnswer(statute_urn(StatuteType.LAW, number, year), False, "t", TODAY)


def test_rn402_1_stored_lookup_asks_the_network_for_other_types_and_stores_it(
    tmp_path: Path,
) -> None:
    file = tmp_path / "c.json"
    with_network = StoredLookup(file, _FakeResolver())
    assert with_network.query_norm(StatuteType.COMPLEMENTARY_LAW, 99, 2020).exists is True
    with_network.save()
    offline = StoredLookup(file).query_norm(StatuteType.COMPLEMENTARY_LAW, 99, 2020)
    assert offline.exists is True
    assert offline.urn == "urn:lex:br:federal:lei.complementar:2020;99"


def test_rn402_1c_stored_lookup_without_a_norm_network_does_not_invent(tmp_path: Path) -> None:
    """A network that only asks laws cannot answer a decree-law: the lookup is missing, and the
    validator's lookup turns it into step 1c."""
    lookup = StoredLookup(tmp_path / "c.json", _LawOnlyNetwork())
    with pytest.raises(MissingLookup):
        lookup.query_norm(StatuteType.DECREE_LAW, 9999, 1940)
    assert LexmlNormLookup(lookup).exists(StatuteType.DECREE_LAW, 9999, 1940) is None
    assert lookup.query_law(9999, 2020).exists is False


# --- Surviving mutants of RN-1xx ---------------------------------------------------------------


def test_rn402_1_memoized_answers_are_kept_per_type_of_norm() -> None:
    """RN-402, step 1, over RN-301 (type + number + year): what is known about a law says
    nothing about the decree-law with the same number and year."""

    class _LawExists:
        def exists(self, type: StatuteType, number: int, year: int) -> bool:
            return type is StatuteType.LAW

    memo = MemoizedNormLookup(_LawExists())
    assert memo.exists(StatuteType.LAW, 9999, 2000) is True
    assert memo.exists(StatuteType.DECREE_LAW, 9999, 2000) is False
