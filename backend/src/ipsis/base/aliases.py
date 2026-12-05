"""Closed dictionary of statute aliases (RN-110).

The table below transcribes RN-110 (v1.1). Changes here require a change in the specification
first.
"""

import re
import unicodedata

_TABLE: dict[str, tuple[str, ...]] = {
    "CF": (
        "CF",
        "CF/88",
        "CRFB",
        "CRFB/88",
        "Constituição",
        "Constituição Federal",
        "Constituição Federal de 1988",
        "Carta Magna",
        "Constituição da República Federativa do Brasil",
    ),
    "CC": (
        "CC",
        "CC/02",
        "CC/2002",
        "Código Civil",
        "NCC",
        "Novo Código Civil",
        "Código Civil de 2002",
    ),
    "CC_1916": (
        "CC/16",
        "CC/1916",
        "Código Civil de 1916",
        "antigo Código Civil",
        "Código Civil dos Estados Unidos do Brasil",
    ),
    "CPC": (
        "CPC",
        "CPC/15",
        "CPC/2015",
        "NCPC",
        "Novo CPC",
        "CPC de 2015",
        "Código de Processo Civil",
        "Novo Código de Processo Civil",
        "Código de Processo Civil de 2015",
    ),
    "CPC_1973": (
        "CPC/73",
        "CPC/1973",
        "CPC de 1973",
        "antigo CPC",
        "Código de Processo Civil de 1973",
    ),
    "CP": ("CP", "Código Penal"),
    "CPP": ("CPP", "Código de Processo Penal"),
    "CLT": ("CLT", "Consolidação das Leis do Trabalho"),
    "CDC": ("CDC", "Código de Defesa do Consumidor", "Código de Proteção e Defesa do Consumidor"),
    "CTN": ("CTN", "Código Tributário Nacional"),
    "ECA": ("ECA", "Estatuto da Criança e do Adolescente"),
    "LGPD": ("LGPD", "Lei Geral de Proteção de Dados", "Lei Geral de Proteção de Dados Pessoais"),
}


def normalize_name(name: str) -> str:
    """RN-110: ignores case, accents and extra spaces."""
    unaccented = "".join(
        c for c in unicodedata.normalize("NFD", name) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", unaccented).strip().casefold()


def _build() -> dict[str, str]:
    aliases: dict[str, str] = {}
    for statute_id, expressions in _TABLE.items():
        for expression in expressions:
            key = normalize_name(expression)
            previous = aliases.setdefault(key, statute_id)
            if previous != statute_id:
                raise ValueError(f"apelido ambíguo na RN-110: {expression!r}")
    return aliases


ALIASES: dict[str, str] = _build()


def resolve_alias(name: str) -> str | None:
    """RN-110: the statute's ID, or None if the name is not in the dictionary (RN-301)."""
    return ALIASES.get(normalize_name(name))


def statute_expressions(statute_id: str) -> tuple[str, ...]:
    """RN-110: the expressions that resolve to the statute, in the table's order."""
    return _TABLE[statute_id]
