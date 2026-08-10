"""Centralized exception -> JSON response mapping (roadmap Sprint 14 §1).

Every error response — whether raised as a domain exception
(app/domain/exceptions.py), a (Starlette/FastAPI) HTTPException, a pydantic
RequestValidationError, or a genuinely unhandled exception — comes back in
the same envelope shape:

    {"error": "<PascalCase code>", "message": "<human text>",
     "detail": <same content, in whatever shape the caller already relies
     on>, "request_id": "<uuid or null>"}

`detail` is not new — it's the field FastAPI's default HTTPException/
validation-error handlers already return, and the one the frontend already
reads (frontend/lib/error-utils.ts: `response.data.detail`). This sprint's
constraints say "do not change API contracts" / "do not modify frontend",
so `detail` is preserved byte-for-byte from FastAPI's own default handler
output; `error`/`message`/`request_id` are additive fields on top, not a
replacement envelope.

register_exception_handlers(app) is called once from app.main.create_app().
Router code should never construct an HTTPException for a condition that
has a domain exception (app/domain/exceptions.py) — raise the domain
exception and let this module translate it, so the mapping lives in one
place instead of being re-decided per endpoint.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.responses import Response

from app.domain.exceptions import (
    ConfigurationError,
    ConversationNotFoundError,
    DocumentIntelligenceError,
    DocumentNotFoundError,
    EmbeddingProviderError,
    LLMGenerationError,
    ProviderUnavailableError,
    RAGError,
    StorageProviderError,
    UnauthorizedDocumentAccessError,
    VectorSearchError,
)

logger = logging.getLogger(__name__)

# Every RAGError subclass that can actually be raised maps to exactly one
# status code here — order doesn't matter, isinstance() below always
# selects on the exception's own (most-derived) type first.
_STATUS_BY_EXCEPTION: dict[type[RAGError], int] = {
    DocumentNotFoundError: status.HTTP_404_NOT_FOUND,
    ConversationNotFoundError: status.HTTP_404_NOT_FOUND,
    UnauthorizedDocumentAccessError: status.HTTP_403_FORBIDDEN,
    EmbeddingProviderError: status.HTTP_502_BAD_GATEWAY,
    VectorSearchError: status.HTTP_502_BAD_GATEWAY,
    LLMGenerationError: status.HTTP_502_BAD_GATEWAY,
    StorageProviderError: status.HTTP_502_BAD_GATEWAY,
    DocumentIntelligenceError: status.HTTP_502_BAD_GATEWAY,
    ProviderUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    ConfigurationError: status.HTTP_500_INTERNAL_SERVER_ERROR,
}

_STATUS_ERROR_CODE: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "BadRequest",
    status.HTTP_401_UNAUTHORIZED: "Unauthorized",
    status.HTTP_403_FORBIDDEN: "Forbidden",
    status.HTTP_404_NOT_FOUND: "NotFound",
    status.HTTP_405_METHOD_NOT_ALLOWED: "MethodNotAllowed",
    status.HTTP_409_CONFLICT: "Conflict",
    status.HTTP_413_CONTENT_TOO_LARGE: "PayloadTooLarge",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "ValidationError",
    status.HTTP_429_TOO_MANY_REQUESTS: "TooManyRequests",
}


def _status_for(exc: RAGError) -> int:
    for exc_type, status_code in _STATUS_BY_EXCEPTION.items():
        if isinstance(exc, exc_type):
            return status_code
    return status.HTTP_500_INTERNAL_SERVER_ERROR  # pragma: no cover - every subclass is mapped


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _envelope(*, error: str, message: str, request_id: str | None) -> dict[str, object]:
    return {"error": error, "message": message, "detail": message, "request_id": request_id}


async def _handle_rag_error(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, RAGError)
    status_code = _status_for(exc)
    request_id = _request_id(request)
    if status_code >= 500:
        logger.error(
            "%s: %s", type(exc).__name__, exc, exc_info=exc, extra={"request_id": request_id}
        )
    else:
        logger.warning("%s: %s", type(exc).__name__, exc, extra={"request_id": request_id})
    return JSONResponse(
        status_code=status_code,
        content=_envelope(error=type(exc).__name__, message=str(exc), request_id=request_id),
    )


async def _handle_http_exception(request: Request, exc: Exception) -> Response:
    assert isinstance(exc, HTTPException)
    # exc.headers (e.g. WWW-Authenticate) is passed straight through, not
    # FastAPI's default handler's *response*.headers — those additionally
    # include a content-length computed for the default {"detail": ...}
    # body, which JSONResponse.init_headers() would then leave untouched
    # (already present in the headers list) instead of recomputing for our
    # larger envelope body below, corrupting the response at the HTTP
    # framing level (uvicorn: "Response content longer than Content-Length")
    # on every single plain HTTPException — including the 401 get_current_user
    # raises on every unauthenticated request.
    request_id = _request_id(request)
    error_code = _STATUS_ERROR_CODE.get(exc.status_code, "HTTPError")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    logger.warning("%s: %s", error_code, message, extra={"request_id": request_id})
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": error_code,
            "message": message,
            "detail": exc.detail,
            "request_id": request_id,
        },
    )


async def _handle_validation_error(request: Request, exc: Exception) -> Response:
    # Same bug class as _handle_http_exception above, same fix: no
    # default_response.headers here either — RequestValidationError carries
    # no caller-supplied headers to preserve in the first place, so there's
    # nothing this needs from FastAPI's default handler at all.
    assert isinstance(exc, RequestValidationError)
    request_id = _request_id(request)
    logger.info("ValidationError: %s", exc.errors(), extra={"request_id": request_id})
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": "ValidationError",
            "message": "Request validation failed",
            "detail": exc.errors(),
            "request_id": request_id,
        },
    )


async def _handle_unexpected_error(request: Request, exc: Exception) -> Response:
    request_id = _request_id(request)
    logger.error(
        "Unhandled exception: %s", exc, exc_info=exc, extra={"request_id": request_id}
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_envelope(
            error="InternalServerError", message="Internal server error", request_id=request_id
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RAGError, _handle_rag_error)
    app.add_exception_handler(HTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
