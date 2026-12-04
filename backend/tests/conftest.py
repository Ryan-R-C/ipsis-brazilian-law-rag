"""Fixtures compartilhadas. Texto legal vem só dos recortes gerados por script (RN-806)."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ipsis.base.lexml import RespostaLexml, urn_lei
from ipsis.domain import TipoDiploma
from ipsis.validator.indice import IndiceBase

FIXTURES = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parents[2]
DIR_BASE = RAIZ / "dados" / "base"
DIR_CACHE = RAIZ / "dados" / "cache"


class ConsultaFalsa:
    """`ConsultaNormas` (RN-402, step 1) with a fixed answer: True, False or None (inconclusive)."""

    def __init__(self, resposta: bool | None) -> None:
        self.resposta = resposta

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        return self.resposta


class ConsultaLexmlFalsa:
    """`ConsultaLexml` for the generator (RN-803) with a fixed answer about every law."""

    def __init__(self, existe: bool | None) -> None:
        self.existe = existe

    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
        return RespostaLexml(urn_lei(numero, ano), self.existe, "título", date(2026, 12, 1))


@pytest.fixture(scope="session")
def indice_base() -> Iterator[IndiceBase]:
    """The validator's view of the versioned base (`dados/base/`), built once per session.
    Shared: tests must not change it; a test that needs other provisions builds its own."""
    from ipsis.assembly import build_index

    index = build_index(DIR_BASE)
    provisions, statutes = dict(index.dispositivos), dict(index.diplomas)
    yield index
    # Shared: a test that changed it would contaminate the others without notice.
    assert index.dispositivos == provisions and index.diplomas == statutes, "indice_base mudou"


def _lista(x: Any) -> list[Any]:
    return x if isinstance(x, list) else ([] if x is None else [x])


@pytest.fixture(scope="session")
def recorte_cc() -> dict[str, Any]:
    dados: dict[str, Any] = json.loads((FIXTURES / "recorte_CC.json").read_text(encoding="utf-8"))
    return dados


def nos_da_fonte(arvore: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Percorre todos os nós da árvore da fonte."""
    pilha = _lista(arvore.get("hasPart"))
    while pilha:
        no = pilha.pop()
        yield no
        pilha.extend(_lista(no.get("hasPart")))


def id_fonte(no: dict[str, Any]) -> str:
    return str(no.get("legislationIdentifier", "")).split("!")[-1]


def no_da_fonte(arvore: dict[str, Any], id_procurado: str) -> dict[str, Any]:
    """Acha um nó da árvore da fonte pelo identificador (parte depois do '!')."""
    for no in nos_da_fonte(arvore):
        if id_fonte(no) == id_procurado:
            return no
    raise KeyError(id_procurado)


def versoes(no: dict[str, Any]) -> list[dict[str, Any]]:
    return _lista(no.get("workExample"))
