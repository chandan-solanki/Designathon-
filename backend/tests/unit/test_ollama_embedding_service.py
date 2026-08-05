import json
from collections.abc import Callable

import httpx
import pytest

from app.providers.local.ollama_embedding_service import (
    OllamaEmbeddingService,
    OllamaEmbeddingServiceError,
)

_Handler = Callable[[httpx.Request], httpx.Response]


def _service_with_handler(transport_handler: _Handler) -> OllamaEmbeddingService:
    client = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))
    return OllamaEmbeddingService(client=client)


async def test_embed_returns_vectors_for_valid_response() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})

    service = _service_with_handler(handler)

    result = await service.embed(["hello", "world"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    assert captured["body"] == {"model": "nomic-embed-text", "input": ["hello", "world"]}


async def test_embed_with_no_texts_makes_no_http_call() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"embeddings": []})

    service = _service_with_handler(handler)

    result = await service.embed([])

    assert result == []
    assert calls == []


@pytest.mark.parametrize("texts", [[""], ["  "], ["valid", ""]])
async def test_embed_raises_value_error_for_empty_text(texts: list[str]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not call Ollama for invalid input")

    service = _service_with_handler(handler)

    with pytest.raises(ValueError, match="empty"):
        await service.embed(texts)


async def test_embed_raises_when_server_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="unavailable"):
        await service.embed(["hello"])


async def test_embed_raises_when_server_times_out() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="timed out"):
        await service.embed(["hello"])


async def test_embed_raises_when_model_not_found() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": 'model "nomic-embed-text" not found'})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="not found"):
        await service.embed(["hello"])


async def test_embed_raises_on_server_error_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal server error")

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="500"):
        await service.embed(["hello"])


async def test_embed_raises_on_missing_embeddings_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": "shape"})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="Unexpected response shape"):
        await service.embed(["hello"])


async def test_embed_raises_on_malformed_json_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="Unexpected response shape"):
        await service.embed(["hello"])


async def test_embed_raises_when_embedding_count_does_not_match_input_count() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    service = _service_with_handler(handler)

    with pytest.raises(OllamaEmbeddingServiceError, match="2 input"):
        await service.embed(["hello", "world"])


async def test_embed_retries_a_dropped_connection_and_recovers() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise httpx.ConnectError("Connection refused", request=request)
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaEmbeddingService(
        client=client, retry_attempts=3, retry_base_delay_seconds=0
    )

    result = await service.embed(["hello"])

    assert result == [[0.1, 0.2]]
    assert attempts == 3


async def test_embed_gives_up_after_exhausting_retry_attempts() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("Connection refused", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaEmbeddingService(
        client=client, retry_attempts=3, retry_base_delay_seconds=0
    )

    with pytest.raises(OllamaEmbeddingServiceError, match="unavailable"):
        await service.embed(["hello"])

    assert attempts == 3


async def test_embed_uses_configured_base_url_and_model() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embeddings": [[0.1]]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = OllamaEmbeddingService(
        base_url="http://ollama.internal:11434", model="custom-model", client=client
    )

    await service.embed(["hello"])

    assert captured["url"] == "http://ollama.internal:11434/api/embed"
    assert captured["body"] == {"model": "custom-model", "input": ["hello"]}
