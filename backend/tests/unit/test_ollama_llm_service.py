import json
from collections.abc import Callable

import httpx
import pytest

from app.domain.models.chat import Message, MessageRole
from app.providers.local.ollama_llm_service import OllamaLLMService, OllamaLLMServiceError

_Handler = Callable[[httpx.Request], httpx.Response]


def _service_with_handler(transport_handler: _Handler) -> OllamaLLMService:
    client = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))
    return OllamaLLMService(client=client)


def _messages() -> list[Message]:
    return [
        Message(role=MessageRole.SYSTEM, content="You are a helpful assistant."),
        Message(role=MessageRole.USER, content="What is the remote work policy?"),
    ]


async def test_complete_returns_content_for_valid_response() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "Remote work is allowed."},
                "done": True,
            },
        )

    service = _service_with_handler(handler)

    result = await service.complete(_messages())

    assert result == "Remote work is allowed."
    assert captured["body"] == {
        "model": "qwen2.5:3b",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "What is the remote work policy?"},
        ],
        "stream": False,
    }


async def test_complete_raises_when_server_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="unavailable"):
        await service.complete(_messages())


async def test_complete_raises_when_server_times_out() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="timed out"):
        await service.complete(_messages())


async def test_complete_raises_when_model_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": 'model "qwen2.5:3b" not found'})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="not found"):
        await service.complete(_messages())


async def test_complete_raises_on_server_error_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal server error")

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="500"):
        await service.complete(_messages())


async def test_complete_raises_on_malformed_json_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="Unexpected response shape"):
        await service.complete(_messages())


async def test_complete_raises_on_missing_message_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": "shape"})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="Unexpected response shape"):
        await service.complete(_messages())


async def test_complete_retries_a_dropped_connection_and_recovers() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise httpx.ConnectError("Connection refused", request=request)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "ok"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaLLMService(client=client, retry_attempts=3, retry_base_delay_seconds=0)

    result = await service.complete(_messages())

    assert result == "ok"
    assert attempts == 3


async def test_complete_gives_up_after_exhausting_retry_attempts() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("Connection refused", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaLLMService(client=client, retry_attempts=3, retry_base_delay_seconds=0)

    with pytest.raises(OllamaLLMServiceError, match="unavailable"):
        await service.complete(_messages())

    assert attempts == 3


async def test_complete_uses_configured_base_url_and_model() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "ok"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaLLMService(
        base_url="http://ollama.internal:11434", model="custom-model", client=client
    )

    await service.complete(_messages())

    assert captured["url"] == "http://ollama.internal:11434/api/chat"


async def test_stream_complete_yields_content_chunks() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        lines = [
            json.dumps({"message": {"role": "assistant", "content": "Remote "}}),
            json.dumps({"message": {"role": "assistant", "content": "work is allowed."}}),
            json.dumps({"message": {"role": "assistant", "content": ""}, "done": True}),
        ]
        return httpx.Response(200, content="\n".join(lines).encode())

    service = _service_with_handler(handler)

    chunks = [chunk async for chunk in service.stream_complete(_messages())]

    assert chunks == ["Remote ", "work is allowed."]


async def test_stream_complete_raises_when_server_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="unavailable"):
        async for _ in service.stream_complete(_messages()):
            pass


async def test_stream_complete_raises_when_server_times_out() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="timed out"):
        async for _ in service.stream_complete(_messages()):
            pass


async def test_stream_complete_raises_when_model_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": 'model "qwen2.5:3b" not found'})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="not found"):
        async for _ in service.stream_complete(_messages()):
            pass


async def test_stream_complete_raises_on_malformed_line() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json\n")

    service = _service_with_handler(handler)

    with pytest.raises(OllamaLLMServiceError, match="Unexpected streamed response shape"):
        async for _ in service.stream_complete(_messages()):
            pass
