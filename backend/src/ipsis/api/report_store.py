"""RN-703: the user's reports on a citation. Keeps only the provision ID, state, error types,
action and date, with no text.

The SQLite table and column names are stored data and keep their Portuguese names.
"""

import sqlite3
import threading
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from ipsis.domain import CitationState, ErrorType


class Action(StrEnum):
    ACCEPT = "ACEITAR"
    REPORT = "REPORTAR"


@dataclass(frozen=True, slots=True)
class Report:
    provision_id: str
    state: CitationState
    errors: tuple[ErrorType, ...]
    action: Action
    reported_on: date


class ReportStore:
    """Reports in their own SQLite file, outside git."""

    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._con:
            self._con.execute(
                "CREATE TABLE IF NOT EXISTS reporte ("
                " dispositivo_id TEXT NOT NULL, estado TEXT NOT NULL, erros TEXT NOT NULL,"
                " acao TEXT NOT NULL, data TEXT NOT NULL)"
            )

    def save(self, r: Report) -> None:
        with self._lock, self._con:
            self._con.execute(
                "INSERT INTO reporte VALUES (?, ?, ?, ?, ?)",
                (r.provision_id, r.state, ",".join(r.errors), r.action, r.reported_on.isoformat()),
            )

    def list_all(self) -> list[Report]:
        with self._lock:
            rows = self._con.execute("SELECT * FROM reporte ORDER BY rowid").fetchall()
        return [
            Report(
                provision_id,
                CitationState(state),
                tuple(ErrorType(x) for x in errors.split(",") if x),
                Action(action),
                date.fromisoformat(reported_on),
            )
            for provision_id, state, errors, action, reported_on in rows
        ]
