"""The base's repository: an injectable interface and its SQLite implementation (exact lookup by
ID, RN-303).

The SQLite database is built from the versioned snapshot in `dados/base/` and stays outside git.
"""

import json
import sqlite3
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ipsis.base.files import (
    block_from_dict,
    block_to_dict,
    provision_from_dict,
    provision_to_dict,
    read_amendment_blocks,
    read_nonstandard_structure,
    read_provisions,
    read_statutes,
    statute_from_dict,
    statute_to_dict,
    to_json,
)
from ipsis.base.ids import canonical_id
from ipsis.domain import AmendmentBlock, Provision, Statute


def date_of_base(statutes: Iterable[Statute]) -> date | None:
    """RN-109: the base's date is the earliest `data_coleta` among the statutes."""
    return min((d.collected_on for d in statutes), default=None)


class BaseRepository(Protocol):
    """Interface used by the validator (which does no direct I/O)."""

    def list_statutes(self) -> list[Statute]: ...

    def get_statute(self, statute_id: str) -> Statute | None: ...

    def get_provision(self, provision_id: str) -> Provision | None: ...

    def children(self, provision_id: str) -> list[Provision]: ...

    def list_provisions(self, statute_id: str) -> list[Provision]: ...

    def base_date(self) -> date | None: ...

    def amendment_blocks(self) -> list[AmendmentBlock]: ...

    def nonstandard_structure(self) -> dict[str, str]: ...


# Table names in Portuguese: the schema exists only in the generated database (never versioned).
_SCHEMA = """
CREATE TABLE IF NOT EXISTS diploma (id TEXT PRIMARY KEY, dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dispositivo (
    id TEXT PRIMARY KEY,
    diploma_id TEXT NOT NULL,
    pai_id TEXT,
    ordem INTEGER NOT NULL,
    dados TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_dispositivo_pai ON dispositivo (pai_id, ordem);
CREATE INDEX IF NOT EXISTS ix_dispositivo_diploma ON dispositivo (diploma_id, ordem);
CREATE TABLE IF NOT EXISTS bloco_alteracao (
    diploma_id TEXT NOT NULL,
    ordem INTEGER NOT NULL,
    dados TEXT NOT NULL,
    PRIMARY KEY (diploma_id, ordem)
);
CREATE TABLE IF NOT EXISTS estrutura_fora_do_padrao (id TEXT PRIMARY KEY, na_fonte TEXT NOT NULL);
"""


def _json(record: dict[str, Any]) -> str:
    return json.dumps(to_json(record), ensure_ascii=False, sort_keys=True)


class SqliteRepository:
    """`BaseRepository` over SQLite."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._con = connection

    @classmethod
    def build(cls, base_dir: Path, db_path: Path | str = ":memory:") -> "SqliteRepository":
        """Builds the SQLite database from `dados/base/` (replacing the file, if it exists)."""
        if db_path != ":memory:":
            Path(db_path).unlink(missing_ok=True)
        con = sqlite3.connect(db_path)
        con.executescript(_SCHEMA)
        with con:
            for statute in read_statutes(base_dir):
                con.execute(
                    "INSERT INTO diploma VALUES (?, ?)",
                    (statute.id, _json(statute_to_dict(statute))),
                )
                con.executemany(
                    "INSERT INTO dispositivo VALUES (?, ?, ?, ?, ?)",
                    (
                        (d.id, d.statute_id, d.parent_id, d.order, _json(provision_to_dict(d)))
                        for d in read_provisions(base_dir, statute.id)
                    ),
                )
                con.executemany(
                    "INSERT INTO bloco_alteracao VALUES (?, ?, ?)",
                    (
                        (statute.id, i, _json(block_to_dict(b)))
                        for i, b in enumerate(read_amendment_blocks(base_dir, statute.id))
                    ),
                )
            con.executemany(
                "INSERT INTO estrutura_fora_do_padrao VALUES (?, ?)",
                read_nonstandard_structure(base_dir).items(),
            )
        return cls(con)

    @classmethod
    def open(cls, db_path: Path) -> "SqliteRepository":
        if not db_path.exists():
            raise FileNotFoundError(db_path)
        return cls(sqlite3.connect(db_path))

    def list_statutes(self) -> list[Statute]:
        rows = self._con.execute("SELECT dados FROM diploma ORDER BY id")
        return [statute_from_dict(json.loads(data)) for (data,) in rows]

    def get_statute(self, statute_id: str) -> Statute | None:
        row = self._con.execute("SELECT dados FROM diploma WHERE id = ?", (statute_id,)).fetchone()
        return statute_from_dict(json.loads(row[0])) if row else None

    def get_provision(self, provision_id: str) -> Provision | None:
        """Exact lookup by the canonical ID (RN-303), accepting `.cpt` as the article's synonym."""
        row = self._con.execute(
            "SELECT dados FROM dispositivo WHERE id = ?", (canonical_id(provision_id),)
        ).fetchone()
        return provision_from_dict(json.loads(row[0])) if row else None

    def children(self, provision_id: str) -> list[Provision]:
        rows = self._con.execute(
            "SELECT dados FROM dispositivo WHERE pai_id = ? ORDER BY ordem",
            (canonical_id(provision_id),),
        )
        return [provision_from_dict(json.loads(data)) for (data,) in rows]

    def list_provisions(self, statute_id: str) -> list[Provision]:
        rows = self._con.execute(
            "SELECT dados FROM dispositivo WHERE diploma_id = ? ORDER BY ordem", (statute_id,)
        )
        return [provision_from_dict(json.loads(data)) for (data,) in rows]

    def base_date(self) -> date | None:
        """RN-109."""
        rows = self._con.execute("SELECT dados FROM diploma")
        return date_of_base(statute_from_dict(json.loads(data)) for (data,) in rows)

    def amendment_blocks(self) -> list[AmendmentBlock]:
        """RN-105 v1.4: texts of other norms reproduced in provisions of the base."""
        rows = self._con.execute("SELECT dados FROM bloco_alteracao ORDER BY diploma_id, ordem")
        return [block_from_dict(json.loads(data)) for (data,) in rows]

    def nonstandard_structure(self) -> dict[str, str]:
        """RN-105 v1.7: provisions that the source puts in a hierarchy outside RN-303 (ID in the
        base → position in the source)."""
        rows = self._con.execute("SELECT id, na_fonte FROM estrutura_fora_do_padrao")
        return dict(rows.fetchall())
