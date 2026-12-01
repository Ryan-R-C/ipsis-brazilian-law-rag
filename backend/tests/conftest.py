"""Fixtures compartilhadas. Texto legal vem só dos recortes gerados por script (RN-806)."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
RAIZ = Path(__file__).resolve().parents[2]
DIR_BASE = RAIZ / "dados" / "base"
DIR_CACHE = RAIZ / "dados" / "cache"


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
