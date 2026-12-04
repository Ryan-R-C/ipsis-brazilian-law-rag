"""POST /api/reportes: the user's report on a citation (RN-703)."""

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from ipsis.api import esquemas as e
from ipsis.api.context import Contexto
from ipsis.api.limites import LimitePorIP
from ipsis.api.reportes import Reporte
from ipsis.api.request_limits import client_ip
from ipsis.api.textos import LIMITE_DIARIO


def build_router(ctx: Contexto, report_limit: LimitePorIP) -> APIRouter:
    router = APIRouter()

    @router.post("/api/reportes", status_code=204, response_class=Response)
    def reportar(pedido: e.PedidoReporte, request: Request) -> Response:
        """RN-703."""
        if not report_limit.registrar(client_ip(request, ctx.ambiente.trust_proxy)):
            message = LIMITE_DIARIO.format(limite=report_limit.limite)
            return JSONResponse({"detalhe": message}, status_code=429)
        if pedido.dispositivo_id not in ctx.validador.indice.dispositivos:
            raise RequestValidationError([])
        ctx.reportes.guardar(
            Reporte(
                pedido.dispositivo_id,
                pedido.estado,
                tuple(pedido.erros),
                pedido.acao,
                ctx.hoje(),
            )
        )
        return Response(status_code=204)

    return router
