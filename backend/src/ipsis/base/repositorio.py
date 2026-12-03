"""Repositório da base: interface injetável e implementação em SQLite (busca exata por ID, RN-303).

O SQLite é gerado a partir do snapshot versionado em `dados/base/` e fica fora do git.
"""

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from ipsis.base.arquivos import (
    diploma_de_dict,
    dispositivo_de_dict,
    ler_blocos,
    ler_diplomas,
    ler_dispositivos,
    ler_estrutura_fora_do_padrao,
    para_json,
)
from ipsis.base.ids import canonizar_id
from ipsis.dominio import BlocoAlteracao, Diploma, Dispositivo


def data_da_base(diplomas: Iterable[Diploma]) -> date | None:
    """RN-109: a data da base é a menor `data_coleta` entre os diplomas."""
    return min((d.data_coleta for d in diplomas), default=None)


class RepositorioBase(Protocol):
    """Interface usada pelo validador (que não faz I/O direto)."""

    def listar_diplomas(self) -> list[Diploma]: ...

    def obter_diploma(self, diploma_id: str) -> Diploma | None: ...

    def obter_dispositivo(self, dispositivo_id: str) -> Dispositivo | None: ...

    def filhos(self, dispositivo_id: str) -> list[Dispositivo]: ...

    def listar_dispositivos(self, diploma_id: str) -> list[Dispositivo]: ...

    def data_base(self) -> date | None: ...

    def blocos_alteracao(self) -> list[BlocoAlteracao]: ...

    def estrutura_fora_do_padrao(self) -> dict[str, str]: ...


_ESQUEMA = """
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


def _json(obj: Any) -> str:
    return json.dumps(para_json(asdict(obj)), ensure_ascii=False, sort_keys=True)


class SqliteRepositorio:
    """RepositorioBase sobre SQLite."""

    def __init__(self, conexao: sqlite3.Connection) -> None:
        self._con = conexao

    @classmethod
    def construir(cls, dir_base: Path, caminho_db: Path | str = ":memory:") -> "SqliteRepositorio":
        """Gera o SQLite a partir de `dados/base/` (substitui o arquivo, se existir)."""
        if caminho_db != ":memory:":
            Path(caminho_db).unlink(missing_ok=True)
        con = sqlite3.connect(caminho_db)
        con.executescript(_ESQUEMA)
        with con:
            for diploma in ler_diplomas(dir_base):
                con.execute("INSERT INTO diploma VALUES (?, ?)", (diploma.id, _json(diploma)))
                con.executemany(
                    "INSERT INTO dispositivo VALUES (?, ?, ?, ?, ?)",
                    (
                        (d.id, d.diploma_id, d.pai_id, d.ordem, _json(d))
                        for d in ler_dispositivos(dir_base, diploma.id)
                    ),
                )
                con.executemany(
                    "INSERT INTO bloco_alteracao VALUES (?, ?, ?)",
                    (
                        (diploma.id, i, _json(b))
                        for i, b in enumerate(ler_blocos(dir_base, diploma.id))
                    ),
                )
            con.executemany(
                "INSERT INTO estrutura_fora_do_padrao VALUES (?, ?)",
                ler_estrutura_fora_do_padrao(dir_base).items(),
            )
        return cls(con)

    @classmethod
    def abrir(cls, caminho_db: Path) -> "SqliteRepositorio":
        if not caminho_db.exists():
            raise FileNotFoundError(caminho_db)
        return cls(sqlite3.connect(caminho_db))

    def listar_diplomas(self) -> list[Diploma]:
        linhas = self._con.execute("SELECT dados FROM diploma ORDER BY id")
        return [diploma_de_dict(json.loads(dados)) for (dados,) in linhas]

    def obter_diploma(self, diploma_id: str) -> Diploma | None:
        linha = self._con.execute(
            "SELECT dados FROM diploma WHERE id = ?", (diploma_id,)
        ).fetchone()
        return diploma_de_dict(json.loads(linha[0])) if linha else None

    def obter_dispositivo(self, dispositivo_id: str) -> Dispositivo | None:
        """Busca exata pelo ID canônico (RN-303), aceitando `.cpt` como sinônimo do artigo."""
        linha = self._con.execute(
            "SELECT dados FROM dispositivo WHERE id = ?", (canonizar_id(dispositivo_id),)
        ).fetchone()
        return dispositivo_de_dict(json.loads(linha[0])) if linha else None

    def filhos(self, dispositivo_id: str) -> list[Dispositivo]:
        linhas = self._con.execute(
            "SELECT dados FROM dispositivo WHERE pai_id = ? ORDER BY ordem",
            (canonizar_id(dispositivo_id),),
        )
        return [dispositivo_de_dict(json.loads(dados)) for (dados,) in linhas]

    def listar_dispositivos(self, diploma_id: str) -> list[Dispositivo]:
        linhas = self._con.execute(
            "SELECT dados FROM dispositivo WHERE diploma_id = ? ORDER BY ordem", (diploma_id,)
        )
        return [dispositivo_de_dict(json.loads(dados)) for (dados,) in linhas]

    def data_base(self) -> date | None:
        """RN-109."""
        linhas = self._con.execute("SELECT dados FROM diploma")
        return data_da_base(diploma_de_dict(json.loads(dados)) for (dados,) in linhas)

    def blocos_alteracao(self) -> list[BlocoAlteracao]:
        """RN-105 v1.4: textos de outras normas reproduzidos em dispositivos da base."""
        linhas = self._con.execute("SELECT dados FROM bloco_alteracao ORDER BY diploma_id, ordem")
        return [BlocoAlteracao(**json.loads(dados)) for (dados,) in linhas]

    def estrutura_fora_do_padrao(self) -> dict[str, str]:
        """RN-105 v1.7: dispositivos que a fonte põe numa hierarquia fora da RN-303 (ID na base
        → posição na fonte)."""
        linhas = self._con.execute("SELECT id, na_fonte FROM estrutura_fora_do_padrao")
        return dict(linhas.fetchall())
