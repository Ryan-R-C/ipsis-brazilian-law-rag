"""GET /api/base: the base's date, statutes, state labels and notices."""

from fastapi import APIRouter

from ipsis.api import esquemas as e
from ipsis.api.context import Contexto, ask_available
from ipsis.api.textos import (
    AVISO_PRIVACIDADE,
    AVISO_RESULTADOS,
    PERGUNTAR_DESLIGADO,
    ROTULOS_DE_ESTADO,
)


def build_router(ctx: Contexto) -> APIRouter:
    router = APIRouter()
    index = ctx.validador.indice
    config = ctx.validador.config

    @router.get("/api/base")
    def base() -> e.RespostaBase:
        """RN-109, RN-601, RN-603, RN-604, RN-702."""
        return e.RespostaBase(
            data_base=index.data_base,
            diplomas=[
                e.Diploma(id=d.id, nome=d.name, url=d.url, data_coleta=d.collected_on)
                for d in index.diplomas.values()
            ],
            estados=[e.EstadoRotulado(estado=k, rotulo=v) for k, v in ROTULOS_DE_ESTADO.items()],
            aviso_resultados=AVISO_RESULTADOS,
            aviso_privacidade=AVISO_PRIVACIDADE.format(provedor=ctx.ambiente.llm_provider),
            limite_caracteres=config.limite_caracteres_entrada,
            perguntar_disponivel=ask_available(ctx),
            extracao_llm=ctx.extrator is not None and ctx.llm_disponivel(),
            aviso_llm=None if ask_available(ctx) else PERGUNTAR_DESLIGADO,
        )

    return router
