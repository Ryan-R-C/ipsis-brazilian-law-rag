"""POST /api/verificar: the Verificar texto mode."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ipsis.api import esquemas as e
from ipsis.api.context import Contexto
from ipsis.api.request_limits import refuse_over_limit
from ipsis.api.serialization import VerificationSerializer


def build_router(ctx: Contexto) -> APIRouter:
    router = APIRouter()

    @router.post("/api/verificar", response_model=e.RespostaVerificar)
    def verificar(
        pedido: e.PedidoVerificar, request: Request
    ) -> e.RespostaVerificar | JSONResponse:
        """RN-505 (sem regeneração) e RN-704. RN-706: com o teto atingido, só regras."""
        refusal = refuse_over_limit(ctx, request, len(pedido.texto))
        if refusal is not None:
            return refusal
        extractor = ctx.extrator if ctx.llm_disponivel() else None
        verified = ctx.validador.verificar_texto(pedido.texto, extrator_llm=extractor)
        return VerificationSerializer(ctx.validador.indice).response(verified)

    return router
