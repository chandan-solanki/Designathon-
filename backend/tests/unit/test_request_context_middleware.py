from starlette.types import Message, Receive, Scope, Send

from app.core.middleware import RequestContextMiddleware


def _scope(headers: list[tuple[bytes, bytes]] | None = None) -> Scope:
    return {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/health",
        "headers": headers or [],
    }


async def _receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


def _capturing_send() -> tuple[Send, list[Message]]:
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    return send, sent


def _response_headers(sent: list[Message]) -> dict[bytes, bytes]:
    start = next(message for message in sent if message["type"] == "http.response.start")
    return dict(start["headers"])


async def test_generates_a_fresh_request_id_when_none_is_supplied() -> None:
    seen_request_id = ""

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal seen_request_id
        seen_request_id = scope["state"]["request_id"]
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    middleware = RequestContextMiddleware(inner)
    send, sent = _capturing_send()

    await middleware(_scope(), _receive, send)

    assert seen_request_id
    headers = _response_headers(sent)
    assert headers[b"x-request-id"].decode() == seen_request_id


async def test_honors_an_inbound_x_request_id_header() -> None:
    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    middleware = RequestContextMiddleware(inner)
    send, sent = _capturing_send()
    scope = _scope(headers=[(b"x-request-id", b"caller-supplied-id")])

    await middleware(scope, _receive, send)

    assert scope["state"]["request_id"] == "caller-supplied-id"
    headers = _response_headers(sent)
    assert headers[b"x-request-id"].decode() == "caller-supplied-id"


async def test_non_http_scopes_pass_through_untouched() -> None:
    called = False

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal called
        called = True
        assert "state" not in scope

    middleware = RequestContextMiddleware(inner)
    send, _sent = _capturing_send()

    await middleware({"type": "lifespan"}, _receive, send)

    assert called
