"""Regression coverage for a real bug found manually (not by these tests
existing beforehand — there was no coverage at all for this module):
_handle_http_exception used to reuse FastAPI's default HTTPException
handler's *response*.headers, which includes a content-length computed for
that response's own {"detail": ...} body — then sent a larger envelope body
under that same (now-stale) header. httpx's ASGITransport (used by
tests/integration/conftest.py) replays ASGI messages in-memory and never
validates content-length against actual body bytes, so an integration test
through that transport could never have caught this — only a real HTTP/1.1
server does (uvicorn's httptools_impl.py raised "Response content longer
than Content-Length", corrupting the connection for any client that enforces
framing strictly, e.g. Next.js's rewrite-proxy fetch client). These tests
assert the actual invariant directly: declared Content-Length must match
the real body length, for every exception type this module maps."""

from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request

from app.api.error_handlers import (
    _handle_http_exception,
    _handle_rag_error,
    _handle_unexpected_error,
    _handle_validation_error,
)
from app.domain.exceptions import DocumentNotFoundError


def _request() -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/chat/sessions",
        "headers": [],
        "state": {"request_id": "test-request-id"},
    }
    return Request(scope)


def _assert_content_length_matches_body(response: object) -> None:
    body = response.body  # type: ignore[attr-defined]
    declared = int(response.headers["content-length"])  # type: ignore[attr-defined]
    assert declared == len(body), (
        f"declared content-length={declared} but body is {len(body)} bytes — "
        "this is exactly the mismatch that made uvicorn's real HTTP protocol "
        "layer corrupt the connection (RuntimeError: Response content longer "
        "than Content-Length)"
    )


async def test_http_exception_content_length_matches_its_larger_envelope_body() -> None:
    # The exact case that hung every unauthenticated request through the
    # frontend's rewrite proxy: get_current_user()'s 401 on every route.
    exc = HTTPException(status_code=401, detail="Missing bearer token")
    response = await _handle_http_exception(_request(), exc)
    _assert_content_length_matches_body(response)


async def test_http_exception_preserves_caller_supplied_headers() -> None:
    # The stated reason default_response.headers was ever consulted in the
    # first place — must survive using exc.headers directly instead.
    exc = HTTPException(
        status_code=401, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"}
    )
    response = await _handle_http_exception(_request(), exc)
    assert response.headers["www-authenticate"] == "Bearer"
    _assert_content_length_matches_body(response)


async def test_http_exception_with_no_custom_headers() -> None:
    exc = HTTPException(status_code=404, detail="Unknown user")
    response = await _handle_http_exception(_request(), exc)
    _assert_content_length_matches_body(response)


async def test_rag_error_content_length_matches_body() -> None:
    exc = DocumentNotFoundError("doc-123")
    response = await _handle_rag_error(_request(), exc)
    _assert_content_length_matches_body(response)


async def test_unexpected_error_content_length_matches_body() -> None:
    response = await _handle_unexpected_error(_request(), ValueError("boom"))
    _assert_content_length_matches_body(response)


async def test_validation_error_content_length_matches_body() -> None:
    exc = RequestValidationError(errors=[])
    response = await _handle_validation_error(_request(), exc)
    _assert_content_length_matches_body(response)
