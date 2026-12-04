"""Parâmetros configuráveis da RN seção 12.

Cada parâmetro pode ser sobrescrito pela variável de ambiente `IPSIS_<NOME>`.
Os valores padrão são os valores iniciais da especificação.
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from typing import Any

PREFIXO_ENV = "IPSIS_"


@dataclass(frozen=True, slots=True)
class Config:
    """RN seção 12."""

    intervalo_atualizacao_dias: int = 7  # RN-109
    max_intervalo: int = 20  # RN-203
    min_palavras_texto_citado: int = 5  # RN-404
    limiar_similaridade_t5: float = 0.6  # RN-402
    max_candidatos: int = 3  # RN-405
    dias_alteracao_recente: int = 365  # RN-402
    t8_experimental: bool = False  # RN-408
    max_regeneracoes: int = 1  # RN-504
    limite_requisicoes_por_ip_dia: int = 20  # RN-704
    limite_caracteres_entrada: int = 10_000  # RN-704
    teto_custo_mensal_usd: float | None = None  # RN-706 ("a definir")
    min_casos_por_tipo: int = 20  # RN-802
    limite_correcao_indevida: float = 0.0  # RN-805 (taxa)


def _booleano(valor: str) -> bool:
    v = valor.strip().lower()
    if v in {"1", "true", "verdadeiro", "sim"}:
        return True
    if v in {"0", "false", "falso", "nao", "não"}:
        return False
    raise ValueError(f"valor booleano inválido: {valor!r}")


_CONVERSORES: dict[object, Callable[[str], Any]] = {
    int: int,
    float: float,
    bool: _booleano,
    float | None: float,
}


def carregar_config(ambiente: Mapping[str, str] | None = None) -> Config:
    """Monta a configuração a partir do ambiente (RN seção 12). Valor inválido gera ValueError."""
    env = os.environ if ambiente is None else ambiente
    valores: dict[str, Any] = {}
    for f in fields(Config):
        bruto = env.get(PREFIXO_ENV + f.name.upper())
        if bruto is None:
            continue
        conversor = _CONVERSORES[f.type]
        try:
            valores[f.name] = conversor(bruto)
        except ValueError as e:
            raise ValueError(f"{PREFIXO_ENV}{f.name.upper()}: {e}") from e
    return Config(**valores)
