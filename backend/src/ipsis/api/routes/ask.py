"""POST /api/perguntar: the Perguntar mode, streamed as server-sent events (RN-606)."""

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ipsis.api import esquemas as e
from ipsis.api.context import Contexto, ask_available
from ipsis.api.request_limits import refuse_over_limit
from ipsis.api.serialization import VerificationSerializer
from ipsis.api.textos import ERRO_PERGUNTAR, PERGUNTAR_DESLIGADO
from ipsis.privacy import log_failure
from ipsis.rag.assistente import Conferindo, Evento, Final, Regenerando, Resultado, Texto
from ipsis.validator.indice import IndiceBase

log = logging.getLogger(__name__)


def _sse(kind: str, data: object) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sse_event(ev: Evento, index: IndiceBase) -> str:
    """RN-606: one assistant event as an SSE message."""
    if isinstance(ev, Texto):
        return _sse("texto", {"versao": ev.versao, "delta": ev.delta})
    if isinstance(ev, Conferindo):
        return _sse("conferindo", {"versao": ev.versao, "trechos": ev.trechos})
    if isinstance(ev, Resultado):
        response = VerificationSerializer(index).response(ev.verificado).model_dump(mode="json")
        data = {"versao": ev.versao, "texto": ev.texto, "resposta": response}
        return _sse("resultado", data)
    if isinstance(ev, Regenerando):
        return _sse("regenerando", {"versao": ev.versao})
    assert isinstance(ev, Final)
    return _sse("final", {"versao": ev.versao})


def build_router(ctx: Contexto) -> APIRouter:
    router = APIRouter()

    @router.post("/api/perguntar", response_model=None)
    def perguntar(pedido: e.PedidoPerguntar, request: Request) -> Response:
        """RN-606: resposta em SSE (texto, conferindo, resultado, regenerando, final). RN-704 e
        RN-706. RN-701: a pergunta e a resposta não vão para log."""
        if not ask_available(ctx):
            return JSONResponse({"detalhe": PERGUNTAR_DESLIGADO}, status_code=503)
        refusal = refuse_over_limit(ctx, request, len(pedido.pergunta))
        if refusal is not None:
            return refusal
        assistant = ctx.assistente
        assert assistant is not None

        def stream() -> Iterator[str]:
            try:
                for ev in assistant.responder(pedido.pergunta):
                    yield _sse_event(ev, ctx.validador.indice)
            except Exception as exc:
                log_failure(log, "erro no Perguntar", exc, level=logging.ERROR)  # RN-701
                yield _sse("erro", {"detalhe": ERRO_PERGUNTAR})

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return router
