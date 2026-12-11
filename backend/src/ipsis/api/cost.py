"""RN-706: monthly cost ceiling of the LLM.

Keeps in a SQLite file outside git only the month and the amount spent, with no text (RN-701).
The month follows the Brasília time zone. The ceiling is checked before each use; a request
already started finishes, so the spending can pass the ceiling by the cost of one answer.

The SQLite table and column names are stored data and keep their Portuguese names.
"""

import sqlite3
import threading
from collections.abc import Callable, Iterable, Mapping
from datetime import date
from pathlib import Path

from ipsis.llm import Prices, Usage


class CostControl:
    def __init__(
        self,
        cap_usd: float | None,
        path: Path | str,
        prices: Mapping[str, Prices],
        today: Callable[[], date],
        *,
        models: Iterable[str] = (),
    ) -> None:
        self.cap_usd = cap_usd
        self._prices = dict(prices)
        self._today = today
        # A model that will be used and has no price turns the LLM off from the start.
        self._unpriced = any(m not in self._prices for m in models)
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._con:
            self._con.execute(
                "CREATE TABLE IF NOT EXISTS custo (mes TEXT PRIMARY KEY, usd REAL NOT NULL)"
            )

    def _month(self) -> str:
        return self._today().strftime("%Y-%m")

    def month_spending(self) -> float:
        with self._lock:
            row = self._con.execute(
                "SELECT usd FROM custo WHERE mes = ?", (self._month(),)
            ).fetchone()
        return float(row[0]) if row else 0.0

    def available(self) -> bool:
        """RN-706. With no ceiling set (parameter "a definir"), the LLM stays off. Using a model
        with no known price also turns it off: the spending would no longer be measured."""
        if self.cap_usd is None or self._unpriced:
            return False
        return self.month_spending() < self.cap_usd

    def record(self, model: str, usage: Usage) -> None:
        prices = self._prices.get(model)
        if prices is None:
            self._unpriced = True
            return
        with self._lock, self._con:
            self._con.execute(
                "INSERT INTO custo (mes, usd) VALUES (?, ?)"
                " ON CONFLICT(mes) DO UPDATE SET usd = usd + excluded.usd",
                (self._month(), prices.cost(usage)),
            )
