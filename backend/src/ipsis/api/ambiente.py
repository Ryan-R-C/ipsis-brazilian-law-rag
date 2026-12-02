"""Configuração da API que não é parâmetro da RN seção 12 (variáveis `IPSIS_*`)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]


class ConfiguracaoInvalida(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class AmbienteApi:
    provedor_llm: str  # RN-702
    confiar_proxy: bool = False  # RN-704: usa o X-Forwarded-For só atrás de um proxy confiável
    consultar_lexml: bool = True  # T1 (RN-402, 1b); desligado, cai no 1c
    caminho_reportes: Path = RAIZ / "dados" / "reportes.sqlite"  # RN-703
    dir_base: Path = RAIZ / "dados" / "base"
    dir_frontend: Path = RAIZ / "frontend" / "dist"


def _sim(valor: str | None, padrao: bool) -> bool:
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "verdadeiro", "sim"}


def carregar_ambiente(env: Mapping[str, str] | None = None) -> AmbienteApi:
    """RN-702: sem o nome do provedor de LLM, o aviso de privacidade ficaria incompleto; a API
    não sobe."""
    e = os.environ if env is None else env
    provedor = (e.get("IPSIS_LLM_PROVEDOR") or "").strip()
    if not provedor:
        raise ConfiguracaoInvalida("defina IPSIS_LLM_PROVEDOR (aviso de privacidade, RN-702)")
    padrao = AmbienteApi(provedor)
    return AmbienteApi(
        provedor,
        confiar_proxy=_sim(e.get("IPSIS_CONFIAR_PROXY"), False),
        consultar_lexml=_sim(e.get("IPSIS_CONSULTAR_LEXML"), True),
        caminho_reportes=Path(e.get("IPSIS_CAMINHO_REPORTES") or padrao.caminho_reportes),
        dir_base=Path(e.get("IPSIS_DIR_BASE") or padrao.dir_base),
        dir_frontend=Path(e.get("IPSIS_DIR_FRONTEND") or padrao.dir_frontend),
    )
