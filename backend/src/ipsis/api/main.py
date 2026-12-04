"""API of the Verificar texto (RN-505, RN-602 to RN-607) and Perguntar (RN-504, RN-606) modes,
with the usage limits (RN-701 to RN-704) and the cost ceiling (RN-706).

Run: `uv run uvicorn --factory ipsis.api.main:criar_app_padrao --reload`.

RN-701: no user text goes to the log. The error handlers answer with fixed messages and log only
the exception type; input validation errors do not echo the text.

The pieces live in their own modules: `context` (`Contexto`), `middleware`, `request_limits`,
`serialization` and one router per endpoint in `routes/`.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ipsis.api.context import Contexto
from ipsis.api.limites import LimitePorIP
from ipsis.api.middleware import BodySizeLimit, ErrorsWithoutText
from ipsis.api.routes import ask, base, reports, verify
from ipsis.api.textos import ENTRADA_INVALIDA

__all__ = ["Contexto", "criar_app", "criar_app_padrao"]

# Reports per IP and per day, apart from the verifications (not an RN parameter: it only keeps
# the RN-703 table from growing without bound).
REPORTS_PER_VERIFICATION = 10
BYTES_PER_CHARACTER = 12  # worst case in JSON ("😀" for one character)
BODY_SLACK_BYTES = 1024  # room for the JSON around the text


def criar_app_padrao() -> FastAPI:
    """Entry point for uvicorn: the API wired by `ipsis.assembly`."""
    from ipsis.assembly import build_api

    return build_api()


def criar_app(ctx: Contexto) -> FastAPI:
    config = ctx.validador.config
    report_limit = ctx.limite_reportes or LimitePorIP(
        ctx.limite.limite * REPORTS_PER_VERIFICATION, ctx.hoje
    )
    app = FastAPI(title="Ipsis", docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.exception_handler(RequestValidationError)
    async def _invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        # RN-701: FastAPI's default response echoes the input; here, none of it comes back.
        return JSONResponse({"detalhe": ENTRADA_INVALIDA}, status_code=422)

    # The order of the routers is the order of the paths in the OpenAPI schema.
    app.include_router(base.build_router(ctx))
    app.include_router(verify.build_router(ctx))
    app.include_router(ask.build_router(ctx))
    app.include_router(reports.build_router(ctx, report_limit))

    if ctx.ambiente.frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=ctx.ambiente.frontend_dir, html=True), name="web")

    maximum = config.limite_caracteres_entrada * BYTES_PER_CHARACTER + BODY_SLACK_BYTES
    app.add_middleware(BodySizeLimit, maximum=maximum)
    app.add_middleware(ErrorsWithoutText)  # the outermost of ours
    return app
