"""Configuração da API que não é parâmetro da RN seção 12 (variáveis `IPSIS_*`)."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ipsis.llm import Precos

RAIZ = Path(__file__).resolve().parents[4]


class ConfiguracaoInvalida(RuntimeError):
    pass


MODELO_PADRAO = "claude-opus-5-5"
EMBEDDINGS_PADRAO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@dataclass(frozen=True, slots=True)
class AmbienteApi:
    provedor_llm: str  # RN-702
    llm_modelo: str = MODELO_PADRAO
    llm_esforco: str = "medium"
    llm_modelo_extracao: str = MODELO_PADRAO
    llm_esforco_extracao: str = "low"
    # RN-706: preço por milhão de tokens. Sem preço, o gasto não é medido e o LLM fica desligado.
    preco_entrada_usd_mtok: float | None = None
    preco_saida_usd_mtok: float | None = None
    preco_extracao_entrada_usd_mtok: float | None = None
    preco_extracao_saida_usd_mtok: float | None = None
    caminho_custo: Path = RAIZ / "dados" / "custo.sqlite"  # RN-706
    dir_cache: Path = RAIZ / "dados" / "cache"  # modelo e vetores de embeddings
    modelo_embeddings: str = EMBEDDINGS_PADRAO
    usar_embeddings: bool = True  # desligado, a busca do RAG é só lexical
    confiar_proxy: bool = False  # RN-704: usa o X-Forwarded-For só atrás de um proxy confiável
    consultar_lexml: bool = True  # T1 (RN-402, 1b); desligado, cai no 1c
    caminho_reportes: Path = RAIZ / "dados" / "reportes.sqlite"  # RN-703
    dir_base: Path = RAIZ / "dados" / "base"
    dir_frontend: Path = RAIZ / "frontend" / "dist"


def precos_por_modelo(a: AmbienteApi) -> dict[str, Precos]:
    """RN-706. A extração usa os preços da geração quando o modelo é o mesmo; com outro modelo,
    precisa dos seus, senão o uso dele desliga o LLM (gasto sem medida)."""
    saida: dict[str, Precos] = {}
    if a.preco_entrada_usd_mtok is not None and a.preco_saida_usd_mtok is not None:
        saida[a.llm_modelo] = Precos(a.preco_entrada_usd_mtok, a.preco_saida_usd_mtok)
    if (
        a.llm_modelo_extracao != a.llm_modelo
        and a.preco_extracao_entrada_usd_mtok is not None
        and a.preco_extracao_saida_usd_mtok is not None
    ):
        saida[a.llm_modelo_extracao] = Precos(
            a.preco_extracao_entrada_usd_mtok, a.preco_extracao_saida_usd_mtok
        )
    return saida


def _sim(valor: str | None, padrao: bool) -> bool:
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "verdadeiro", "sim"}


def _numero(valor: str | None, nome: str) -> float | None:
    if valor is None or not valor.strip():
        return None
    try:
        return float(valor)
    except ValueError as e:
        raise ConfiguracaoInvalida(f"{nome}: número inválido") from e


def carregar_ambiente(env: Mapping[str, str] | None = None) -> AmbienteApi:
    """RN-702: sem o nome do provedor de LLM, o aviso de privacidade ficaria incompleto; a API
    não sobe."""
    e = os.environ if env is None else env
    provedor = (e.get("IPSIS_LLM_PROVEDOR") or "").strip()
    if not provedor:
        raise ConfiguracaoInvalida("defina IPSIS_LLM_PROVEDOR (aviso de privacidade, RN-702)")
    padrao = AmbienteApi(provedor)
    modelo = (e.get("IPSIS_LLM_MODELO") or "").strip() or padrao.llm_modelo
    modelo_extracao = (e.get("IPSIS_LLM_MODELO_EXTRACAO") or "").strip() or modelo
    precos = {
        nome: _numero(e.get(f"IPSIS_LLM_{nome.upper()}_USD_MTOK"), nome)
        for nome in (
            "preco_entrada",
            "preco_saida",
            "preco_extracao_entrada",
            "preco_extracao_saida",
        )
    }
    return AmbienteApi(
        provedor,
        llm_modelo=modelo,
        llm_esforco=(e.get("IPSIS_LLM_ESFORCO") or "").strip() or padrao.llm_esforco,
        llm_modelo_extracao=modelo_extracao,
        llm_esforco_extracao=(e.get("IPSIS_LLM_ESFORCO_EXTRACAO") or "").strip()
        or padrao.llm_esforco_extracao,
        preco_entrada_usd_mtok=precos["preco_entrada"],
        preco_saida_usd_mtok=precos["preco_saida"],
        preco_extracao_entrada_usd_mtok=precos["preco_extracao_entrada"],
        preco_extracao_saida_usd_mtok=precos["preco_extracao_saida"],
        caminho_custo=Path(e.get("IPSIS_CAMINHO_CUSTO") or padrao.caminho_custo),
        dir_cache=Path(e.get("IPSIS_DIR_CACHE") or padrao.dir_cache),
        modelo_embeddings=(e.get("IPSIS_MODELO_EMBEDDINGS") or "").strip()
        or padrao.modelo_embeddings,
        usar_embeddings=_sim(e.get("IPSIS_USAR_EMBEDDINGS"), True),
        confiar_proxy=_sim(e.get("IPSIS_CONFIAR_PROXY"), False),
        consultar_lexml=_sim(e.get("IPSIS_CONSULTAR_LEXML"), True),
        caminho_reportes=Path(e.get("IPSIS_CAMINHO_REPORTES") or padrao.caminho_reportes),
        dir_base=Path(e.get("IPSIS_DIR_BASE") or padrao.dir_base),
        dir_frontend=Path(e.get("IPSIS_DIR_FRONTEND") or padrao.dir_frontend),
    )
