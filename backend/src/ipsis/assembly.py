"""Composition root: the one place that wires the base index, the validator, the RAG search
and the LLM clients. Used by the API, the evaluation scripts and `python -m ipsis.rag`.

Nothing else builds these objects by hand, except the tests, which pass fakes.
"""

import logging
from collections.abc import Callable
from pathlib import Path

import httpx
from fastapi import FastAPI

from ipsis.base.lexml import (
    ConsultaNormasLexml,
    MemoizedNormLookup,
    NoNormLookup,
    ResolverLexml,
)
from ipsis.base.repositorio import SqliteRepositorio
from ipsis.clock import today_in_brazil
from ipsis.config import Config, carregar_config
from ipsis.environment import Environment, load_environment, prices_by_model
from ipsis.llm import ExtratorPorLLM, ModeloDeTexto
from ipsis.llm.cliente import Medidor
from ipsis.llm.provedores import criar_cliente
from ipsis.privacy import log_failure
from ipsis.rag.assistente import Assistente
from ipsis.rag.busca import BuscaHibrida, Embutidor, EmbutidorFastembed
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import ConsultaNormas, Validador

log = logging.getLogger(__name__)

LEXML_TIMEOUT_S = 5.0  # one citation waits at most this long for LexML (RN-402, 1c)


def build_index(base_dir: Path) -> IndiceBase:
    """The in-memory view of the base in `base_dir` (`dados/base/`)."""
    return IndiceBase(SqliteRepositorio.construir(base_dir))


def norm_lookup(env: Environment) -> ConsultaNormas:
    """RN-402, step 1: LexML through the URN resolver, memoized; off, always inconclusive."""
    if not env.query_lexml:
        return NoNormLookup()
    client = httpx.Client(timeout=LEXML_TIMEOUT_S, follow_redirects=True)
    return MemoizedNormLookup(ConsultaNormasLexml(ResolverLexml(client)))


def build_validator(
    index: IndiceBase,
    lookup: ConsultaNormas,
    config: Config | None = None,
    search: BuscaHibrida | None = None,
) -> Validador:
    """RN-402. `search` only orders candidates (RN-405); without it, similarity and neighbors."""
    return Validador(index, lookup, config or carregar_config(), busca=search)


def make_embedder(env: Environment) -> Embutidor | None:
    """Without the embedding model (turned off, or no network to download it), the RAG search is
    lexical only."""
    if not env.use_embeddings:
        return None
    try:
        return EmbutidorFastembed(env.embedding_model, env.cache_dir / "modelos")
    except Exception as exc:
        log_failure(log, "embeddings indisponíveis, busca só lexical", exc)  # RN-701
        return None


def build_search(index: IndiceBase, env: Environment) -> BuscaHibrida:
    """Hybrid search (BM25 + local embeddings) over the articles in force."""
    return BuscaHibrida(index, make_embedder(env), dir_cache=env.cache_dir / "rag")


def create_llm_client(env: Environment, *, extraction: bool, meter: Medidor) -> ModeloDeTexto:
    """The client of the configured provider, for generation or for extraction (RN-201). Every
    call reports its token usage to `meter` (RN-706)."""
    model = env.llm_extraction_model if extraction else env.llm_model
    effort = env.llm_extraction_effort if extraction else env.llm_effort
    return criar_cliente(env.llm_provider, model, effort, meter, base_url=env.llm_base_url)


def build_assistant(
    env: Environment,
    validator: Validador,
    search: BuscaHibrida,
    meter: Medidor,
    *,
    llm_available: Callable[[], bool] | None = None,
) -> Assistente:
    """The Perguntar mode (RN-504): generation, LLM extraction and regeneration."""
    generator = create_llm_client(env, extraction=False, meter=meter)
    extractor = ExtratorPorLLM(create_llm_client(env, extraction=True, meter=meter))
    if llm_available is None:
        return Assistente(validator, search, generator, extractor)
    return Assistente(validator, search, generator, extractor, llm_disponivel=llm_available)


def build_api(env: Environment | None = None, config: Config | None = None) -> FastAPI:
    """The API with the base in `dados/base/` and the `IPSIS_*` variables."""
    from ipsis.api.custo import ControleDeCusto
    from ipsis.api.limites import LimitePorIP
    from ipsis.api.main import Contexto, criar_app
    from ipsis.api.reportes import Reportes

    env = env or load_environment()
    config = config or carregar_config()
    index = build_index(env.base_dir)
    search = build_search(index, env)
    validator = build_validator(index, norm_lookup(env), config, search)
    cost = ControleDeCusto(
        config.teto_custo_mensal_usd,
        env.cost_path,
        prices_by_model(env),
        today_in_brazil,
        modelos=(env.llm_model, env.llm_extraction_model),
    )
    assistant = build_assistant(
        env, validator, search, cost.registrar, llm_available=cost.disponivel
    )
    context = Contexto(
        validator,
        env,
        LimitePorIP(config.limite_requisicoes_por_ip_dia, today_in_brazil),
        Reportes(env.reports_path),
        assistente=assistant,
        custo=cost,
        extrator=assistant.extrator,
    )
    return criar_app(context)
