"""ASGI middlewares of the API: the request body limit (RN-704) and the error guard that keeps
user text out of the logs (RN-701)."""

import logging

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ipsis.api.texts import BODY_TOO_LARGE, INTERNAL_ERROR
from ipsis.privacy import log_failure

log = logging.getLogger(__name__)


class BodySizeLimit:
    """RN-704: refuses a body much larger than the character limit before reading the JSON. It
    counts the bytes received, so it also holds without Content-Length (chunked body)."""

    def __init__(self, app: ASGIApp, maximum: int) -> None:
        self.app, self.maximum = app, maximum

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        chunks: list[bytes] = []
        total = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            body = msg.get("body", b"")
            total += len(body)
            if total > self.maximum:
                response = JSONResponse({"detalhe": BODY_TOO_LARGE}, status_code=413)
                await response(scope, receive, send)
                return
            chunks.append(body)
            if not msg.get("more_body", False):
                break
        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


class ErrorsWithoutText:
    """RN-701: catches the exception before Starlette, which would re-raise it to the server
    (uvicorn logs the traceback with the message, which may contain user text). Here only the
    type goes to the log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def send_tracking(msg: Message) -> None:
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
            await send(msg)

        try:
            await self.app(scope, receive, send_tracking)
        except Exception as exc:
            log_failure(log, "API error", exc, level=logging.ERROR)  # RN-701
            if scope["type"] == "http" and not started:
                await JSONResponse({"detalhe": INTERNAL_ERROR}, status_code=500)(
                    scope, receive, send
                )
