"""RN-706: monthly cost cap. Stores only the month and the amount spent, no text."""

import sqlite3
from datetime import UTC, date, datetime, tzinfo
from pathlib import Path

import pytest

from ipsis import clock
from ipsis.api.cost import CostControl
from ipsis.llm import Prices, Usage

PRICES = {"m": Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)}


def _control(tmp_path: Path, cap: float | None, day: list[date]) -> CostControl:
    return CostControl(cap, tmp_path / "custo.sqlite", PRICES, lambda: day[0])


def test_rn706_without_cap_ask_stays_off(tmp_path: Path) -> None:
    assert not _control(tmp_path, None, [date(2026, 12, 2)]).available()


def test_rn706_cap_reached_turns_off_and_next_month_turns_on(tmp_path: Path) -> None:
    day = [date(2026, 12, 2)]
    c = _control(tmp_path, 10.0, day)
    assert c.available()
    c.record("m", Usage(1_000_000, 250_000))  # 4 + 5 = 9 dollars
    assert c.available() and round(c.month_spending(), 6) == 9.0
    c.record("m", Usage(250_000, 0))  # +1
    assert not c.available()
    day[0] = date(2027, 1, 1)
    assert c.available() and c.month_spending() == 0.0


def test_rn706_spending_survives_restart(tmp_path: Path) -> None:
    day = [date(2026, 12, 2)]
    _control(tmp_path, 10.0, day).record("m", Usage(2_500_000, 0))
    assert not _control(tmp_path, 10.0, day).available()


def test_rn706_model_without_price_turns_off(tmp_path: Path) -> None:
    c = _control(tmp_path, 10.0, [date(2026, 12, 2)])
    c.record("outro", Usage(1, 1))
    assert not c.available()


def test_rn706_used_model_without_price_turns_off_from_the_start(tmp_path: Path) -> None:
    c = CostControl(
        10.0, tmp_path / "c.sqlite", PRICES, lambda: date(2026, 12, 2), models=["m", "outro"]
    )
    assert not c.available()
    c = CostControl(10.0, tmp_path / "c.sqlite", PRICES, lambda: date(2026, 12, 2), models=["m"])
    assert c.available()


def test_rn701_table_has_only_month_and_amount(tmp_path: Path) -> None:
    c = _control(tmp_path, 10.0, [date(2026, 12, 2)])
    c.record("m", Usage(10, 10))
    con = sqlite3.connect(tmp_path / "custo.sqlite")
    columns = [r[1] for r in con.execute("PRAGMA table_info(custo)")]
    assert columns == ["mes", "usd"]


# --- Surviving mutants of RN-7xx -----------------------------------------------------------------


@pytest.mark.parametrize("later", [date(2027, 1, 31), date(2027, 2, 1), date(2028, 1, 15)])
def test_rn706_the_cap_is_for_one_month_of_one_year(tmp_path: Path, later: date) -> None:
    """RN-706: "Ao atingir `TETO_CUSTO_MENSAL_USD`". The same month keeps the spending; the next
    month, and the same month of the next year, start from zero."""
    day = [date(2027, 1, 15)]
    c = _control(tmp_path, 10.0, day)
    c.record("m", Usage(2_500_000, 0))  # 10 dollars
    day[0] = later
    assert c.available() == ((later.year, later.month) != (2027, 1))


def test_rn706_the_month_turns_at_midnight_in_brazil(monkeypatch: pytest.MonkeyPatch) -> None:
    """RN-706; CLAUDE.md: the date is the one in Brazil's time zone (`clock.py`). At 01:00 UTC
    on 1 January it is still 31 December in Brazil."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return datetime(2027, 1, 1, 1, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(clock, "datetime", Frozen)
    assert clock.today_in_brazil() == date(2026, 12, 31)
