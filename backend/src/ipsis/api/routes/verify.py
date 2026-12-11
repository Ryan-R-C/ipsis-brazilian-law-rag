"""POST /api/verificar: the Verificar texto mode."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ipsis.api import schemas as e
from ipsis.api.context import ApiContext
from ipsis.api.request_limits import refuse_over_limit
from ipsis.api.serialization import VerificationSerializer


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/verificar",
        response_model=e.VerifyResponse,
        operation_id="verificar_api_verificar_post",
        summary="Verificar",
    )
    def verify(request_body: e.VerifyRequest, request: Request) -> e.VerifyResponse | JSONResponse:
        """RN-505 (no regeneration) and RN-704. RN-706: with the ceiling reached, rules only."""
        refusal = refuse_over_limit(ctx, request, len(request_body.text))
        if refusal is not None:
            return refusal
        extractor = ctx.extractor if ctx.llm_available() else None
        verified = ctx.validator.check_text(request_body.text, llm_extractor=extractor)
        return VerificationSerializer(ctx.validator.index).response(verified)

    return router
