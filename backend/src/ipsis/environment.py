"""Settings that are not RN section 12 parameters (`IPSIS_*` variables).

The variable names are a contract with `.env.example` and the README and stay in Portuguese.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ipsis.llm import Precos
from ipsis.llm.provedores import provedor as llm_provider

ROOT = Path(__file__).resolve().parents[3]


class InvalidConfiguration(RuntimeError):
    pass


DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@dataclass(frozen=True, slots=True)
class Environment:
    llm_provider: str  # RN-702: name shown in the notice; picks the client (`llm.provedores`)
    llm_model: str = DEFAULT_MODEL
    llm_effort: str = "medium"
    llm_extraction_model: str = DEFAULT_MODEL
    llm_extraction_effort: str = "low"
    # RN-706: price per million tokens. Without a price, spending is not measured and the LLM
    # stays off.
    input_price_usd_mtok: float | None = None
    output_price_usd_mtok: float | None = None
    extraction_input_price_usd_mtok: float | None = None
    extraction_output_price_usd_mtok: float | None = None
    cost_path: Path = ROOT / "dados" / "custo.sqlite"  # RN-706
    cache_dir: Path = ROOT / "dados" / "cache"  # embedding model and vectors
    embedding_model: str = DEFAULT_EMBEDDINGS
    use_embeddings: bool = True  # off: the RAG search is lexical only
    trust_proxy: bool = False  # RN-704: use X-Forwarded-For only behind a trusted proxy
    query_lexml: bool = True  # T1 (RN-402, 1b); off, it falls to 1c
    reports_path: Path = ROOT / "dados" / "reportes.sqlite"  # RN-703
    base_dir: Path = ROOT / "dados" / "base"
    frontend_dir: Path = ROOT / "frontend" / "dist"
    llm_base_url: str | None = None  # another address for an OpenAI-compatible API


def prices_by_model(env: Environment) -> dict[str, Precos]:
    """RN-706. Extraction uses the generation prices when the model is the same; another model
    needs its own, or using it turns the LLM off (unmeasured spending)."""
    prices: dict[str, Precos] = {}
    if env.input_price_usd_mtok is not None and env.output_price_usd_mtok is not None:
        prices[env.llm_model] = Precos(env.input_price_usd_mtok, env.output_price_usd_mtok)
    if (
        env.llm_extraction_model != env.llm_model
        and env.extraction_input_price_usd_mtok is not None
        and env.extraction_output_price_usd_mtok is not None
    ):
        prices[env.llm_extraction_model] = Precos(
            env.extraction_input_price_usd_mtok, env.extraction_output_price_usd_mtok
        )
    return prices


def provider_key_env(env: Environment) -> str:
    """Name of the variable holding the provider's API key (kept only in .env)."""
    return llm_provider(env.llm_provider).chave_env


def _flag(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "verdadeiro", "sim"}


def _number(value: str | None, name: str) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value)
    except ValueError as e:
        raise InvalidConfiguration(f"{name}: número inválido") from e


def _text(e: Mapping[str, str], name: str) -> str:
    return (e.get(name) or "").strip()


def _price(e: Mapping[str, str], name: str) -> float | None:
    var = f"IPSIS_LLM_PRECO_{name}_USD_MTOK"
    return _number(e.get(var), var)


def load_environment(env: Mapping[str, str] | None = None) -> Environment:
    """RN-702: without the LLM provider's name the privacy notice would be incomplete, so the
    API does not start."""
    e = os.environ if env is None else env
    name = _text(e, "IPSIS_LLM_PROVEDOR")
    if not name:
        raise InvalidConfiguration("defina IPSIS_LLM_PROVEDOR (aviso de privacidade, RN-702)")
    try:
        p = llm_provider(name)
    except KeyError as exc:
        raise InvalidConfiguration(str(exc.args[0])) from exc
    default = Environment(p.nome)
    model = _text(e, "IPSIS_LLM_MODELO")
    if not model and p.compativel_openai:
        # The default model is Anthropic's; other providers must choose one.
        raise InvalidConfiguration(f"defina IPSIS_LLM_MODELO (provedor {p.nome})")
    model = model or default.llm_model
    # Effort: Anthropic has defaults for generation and extraction; others only if set.
    default_effort = (
        ("", "")
        if p.compativel_openai
        else (
            default.llm_effort,
            default.llm_extraction_effort,
        )
    )
    return Environment(
        p.nome,
        llm_model=model,
        llm_effort=_text(e, "IPSIS_LLM_ESFORCO") or default_effort[0],
        llm_extraction_model=_text(e, "IPSIS_LLM_MODELO_EXTRACAO") or model,
        llm_extraction_effort=_text(e, "IPSIS_LLM_ESFORCO_EXTRACAO") or default_effort[1],
        cost_path=Path(e.get("IPSIS_CAMINHO_CUSTO") or default.cost_path),
        cache_dir=Path(e.get("IPSIS_DIR_CACHE") or default.cache_dir),
        embedding_model=_text(e, "IPSIS_MODELO_EMBEDDINGS") or default.embedding_model,
        use_embeddings=_flag(e.get("IPSIS_USAR_EMBEDDINGS"), True),
        trust_proxy=_flag(e.get("IPSIS_CONFIAR_PROXY"), False),
        query_lexml=_flag(e.get("IPSIS_CONSULTAR_LEXML"), True),
        reports_path=Path(e.get("IPSIS_CAMINHO_REPORTES") or default.reports_path),
        base_dir=Path(e.get("IPSIS_DIR_BASE") or default.base_dir),
        frontend_dir=Path(e.get("IPSIS_DIR_FRONTEND") or default.frontend_dir),
        llm_base_url=_text(e, "IPSIS_LLM_BASE_URL") or None,
        input_price_usd_mtok=_price(e, "ENTRADA"),
        output_price_usd_mtok=_price(e, "SAIDA"),
        extraction_input_price_usd_mtok=_price(e, "EXTRACAO_ENTRADA"),
        extraction_output_price_usd_mtok=_price(e, "EXTRACAO_SAIDA"),
    )
