"""RN-703: reportes do usuário sobre uma citação. Guarda só `dispositivo_id`, estado, tipos de
erro, ação e data, sem nenhum texto."""

import sqlite3
import threading
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from ipsis.domain import CitationState, ErrorType


class Acao(StrEnum):
    ACEITAR = "ACEITAR"
    REPORTAR = "REPORTAR"


@dataclass(frozen=True, slots=True)
class Reporte:
    dispositivo_id: str
    estado: CitationState
    erros: tuple[ErrorType, ...]
    acao: Acao
    data: date


class Reportes:
    """Reportes num SQLite próprio, fora do git."""

    def __init__(self, caminho: Path | str) -> None:
        if isinstance(caminho, Path):
            caminho.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(caminho, check_same_thread=False)
        self._trava = threading.Lock()
        with self._trava, self._con:
            self._con.execute(
                "CREATE TABLE IF NOT EXISTS reporte ("
                " dispositivo_id TEXT NOT NULL, estado TEXT NOT NULL, erros TEXT NOT NULL,"
                " acao TEXT NOT NULL, data TEXT NOT NULL)"
            )

    def guardar(self, r: Reporte) -> None:
        with self._trava, self._con:
            self._con.execute(
                "INSERT INTO reporte VALUES (?, ?, ?, ?, ?)",
                (r.dispositivo_id, r.estado, ",".join(r.erros), r.acao, r.data.isoformat()),
            )

    def listar(self) -> list[Reporte]:
        with self._trava:
            linhas = self._con.execute("SELECT * FROM reporte ORDER BY rowid").fetchall()
        return [
            Reporte(
                d,
                CitationState(e),
                tuple(ErrorType(x) for x in erros.split(",") if x),
                Acao(a),
                date.fromisoformat(dt),
            )
            for d, e, erros, a, dt in linhas
        ]
