"""POST /api/perguntar: the Perguntar mode, streamed as server-sent events (RN-606).

The event names and data fields are part of the API contract and keep their Portuguese names.
"""

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ipsis.api import schemas as e
from ipsis.api.context import ApiContext, ask_available
from ipsis.api.request_limits import refuse_over_limit
from ipsis.api.serialization import VerificationSerializer
from ipsis.api.texts import ASK_DISABLED, ASK_ERROR
from ipsis.privacy import log_failure
from ipsis.rag.assistant import Checking, Event, Final, Regenerating, Result, TextDelta
from ipsis.validator.index import BaseIndex

log = logging.getLogger(__name__)


def _sse(kind: str, data: object) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sse_event(ev: Event, index: BaseIndex) -> str:
    """RN-606: one assistant event as an SSE message."""
    if isinstance(ev, TextDelta):
        return _sse("texto", {"versao": ev.version, "delta": ev.delta})
    if isinstance(ev, Checking):
        return _sse("conferindo", {"versao": ev.version, "trechos": ev.spans})
    if isinstance(ev, Result):
        response = VerificationSerializer(index).response(ev.checked)
        data = {
            "versao": ev.version,
            "texto": ev.text,
            "resposta": response.model_dump(mode="json", by_alias=True),
        }
        return _sse("resultado", data)
    if isinstance(ev, Regenerating):
        return _sse("regenerando", {"versao": ev.version})
    assert isinstance(ev, Final)
    return _sse("final", {"versao": ev.version})


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/api/perguntar",
        response_model=None,
        operation_id="perguntar_api_perguntar_post",
        summary="Perguntar",
    )
    def ask(request_body: e.AskRequest, request: Request) -> Response:
        """RN-606: answer as SSE (texto, conferindo, resultado, regenerando, final). RN-704 and
        RN-706. RN-701: the question and the answer do not go to the log."""
        if not ask_available(ctx):
            return JSONResponse({"detalhe": ASK_DISABLED}, status_code=503)
        refusal = refuse_over_limit(ctx, request, len(request_body.question))
        if refusal is not None:
            return refusal
        assistant = ctx.assistant
        assert assistant is not None

        def stream() -> Iterator[str]:
            try:
                for ev in assistant.answer(request_body.question):
                    yield _sse_event(ev, ctx.validator.index)
            except Exception as exc:
                log_failure(log, "Perguntar error", exc, level=logging.ERROR)  # RN-701
                yield _sse("erro", {"detalhe": ASK_ERROR})

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return router
