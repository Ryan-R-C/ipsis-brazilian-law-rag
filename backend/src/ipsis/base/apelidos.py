"""Dicionário fechado de apelidos de diplomas (RN-110).

A tabela abaixo transcreve a RN-110 (v1.1). Mudanças aqui exigem mudança na especificação antes.
"""

import re
import unicodedata

_TABELA: dict[str, tuple[str, ...]] = {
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


def normalizar_nome(nome: str) -> str:
    """RN-110: ignora maiúsculas, acentos e espaços extras."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", nome) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def _montar() -> dict[str, str]:
    apelidos: dict[str, str] = {}
    for diploma_id, expressoes in _TABELA.items():
        for expressao in expressoes:
            chave = normalizar_nome(expressao)
            anterior = apelidos.setdefault(chave, diploma_id)
            if anterior != diploma_id:
                raise ValueError(f"apelido ambíguo na RN-110: {expressao!r}")
    return apelidos


APELIDOS: dict[str, str] = _montar()


def resolver_apelido(nome: str) -> str | None:
    """RN-110: devolve o ID do diploma, ou None se o nome não está no dicionário (RN-301)."""
    return APELIDOS.get(normalizar_nome(nome))


def expressoes_do_diploma(diploma_id: str) -> tuple[str, ...]:
    """RN-110: expressões que resolvem para o diploma, na ordem da tabela."""
    return _TABELA[diploma_id]
