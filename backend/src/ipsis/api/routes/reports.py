"""POST /api/reportes: the user's report on a citation (RN-703)."""

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from ipsis.api import schemas as e
from ipsis.api.context import ApiContext
from ipsis.api.limits import PerIPLimit
from ipsis.api.report_store import Report
from ipsis.api.request_limits import client_ip
from ipsis.api.texts import DAILY_LIMIT


def build_router(ctx: ApiContext, report_limit: PerIPLimit) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/reportes",
        status_code=204,
        response_class=Response,
        operation_id="reportar_api_reportes_post",
        summary="Reportar",
    )
    def report(request_body: e.ReportRequest, request: Request) -> Response:
        """RN-703."""
        if not report_limit.register(client_ip(request, ctx.environment.trust_proxy)):
            message = DAILY_LIMIT.format(limit=report_limit.limit)
            return JSONResponse({"detalhe": message}, status_code=429)
        if request_body.provision_id not in ctx.validator.index.provisions:
            raise RequestValidationError([])
        ctx.reports.save(
            Report(
                request_body.provision_id,
                request_body.state,
                tuple(request_body.errors),
                request_body.action,
                ctx.today(),
            )
        )
        return Response(status_code=204)

    return router
