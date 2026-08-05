"""Request tracing + access logging (roadmap Sprint 14 §2, §3).

Implemented as a raw ASGI middleware, not Starlette's BaseHTTPMiddleware,
deliberately: BaseHTTPMiddleware fully buffers the response through an
in-memory iterator before any of it reaches the client, which defeats
StreamingResponse/SSE (POST /api/v1/chat streams `event: token` chunks as
they're produced — see app/api/v1/chat.py). A raw ASGI middleware only
wraps `send`, so response bytes still flow through untouched and streaming
behavior (roadmap §17) is unaffected.
"""

import logging
import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.request")

_REQUEST_ID_HEADER = b"x-request-id"


class RequestContextMiddleware:
    """Assigns every HTTP request a request_id — honoring an inbound
    X-Request-ID if the caller already supplied one (e.g. from an upstream
    gateway), minting a fresh uuid4 otherwise — stores it on
    `request.state.request_id` (so route handlers and error_handlers.py
    can read it), echoes it back as a response header, and logs one
    structured "request completed" line per request: method, path,
    status_code, latency_ms, request_id, and user_id (populated by
    core/security.py's get_current_user() on authenticated routes; None on
    /health, /auth/dev-login, and anything that 401s before that
    dependency resolves)."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        request_id = _extract_request_id(scope) or str(uuid.uuid4())
        state: dict[str, Any] = scope.setdefault("state", {})
        state["request_id"] = request_id

        started = time.monotonic()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((_REQUEST_ID_HEADER, request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        finally:
            latency_ms = (time.monotonic() - started) * 1000
            logger.info(
                "request completed",
                extra={
                    "request_id": request_id,
                    "user_id": state.get("user_id"),
                    "method": scope.get("method"),
                    "path": scope.get("path"),
                    "status_code": status_code,
                    "latency_ms": round(latency_ms, 2),
                },
            )


def _extract_request_id(scope: Scope) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == _REQUEST_ID_HEADER:
            decoded: str = value.decode("ascii", "replace").strip()
            if decoded:
                return decoded
    return None
