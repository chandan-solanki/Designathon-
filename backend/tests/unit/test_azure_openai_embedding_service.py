import json
from collections.abc import Callable

import httpx
import pytest
from openai import AsyncAzureOpenAI

from app.providers.azure.azure_openai_embedding_service import (
    AzureOpenAIEmbeddingService,
    AzureOpenAIEmbeddingServiceError,
)
from app.providers.local._embedding_cache import EmbeddingCache

_Handler = Callable[[httpx.Request], httpx.Response]


def _service_with_handler(
    transport_handler: _Handler, cache: EmbeddingCache | None = None
) -> AzureOpenAIEmbeddingService:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))
    client = AsyncAzureOpenAI(
        azure_endpoint="https://test-resource.openai.azure.com",
        api_key="test-key",
        api_version="2024-10-21",
        azure_deployment="embedding-deployment",
        http_client=http_client,
        max_retries=0,
    )
    return AzureOpenAIEmbeddingService(
        endpoint="https://test-resource.openai.azure.com",
        api_key="test-key",
        deployment="embedding-deployment",
        cache=cache,
        client=client,
    )


def _embeddings_response(vectors: list[list[float]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "object": "list",
            "model": "text-embedding-3-small",
            "data": [
                {"object": "embedding", "index": index, "embedding": vector}
                for index, vector in enumerate(vectors)
            ],
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    )


async def test_embed_returns_vectors_for_valid_response() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return _embeddings_response([[0.1, 0.2], [0.3, 0.4]])

    service = _service_with_handler(handler)

    result = await service.embed(["hello", "world"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    assert "embedding-deployment" in str(captured["url"])
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["input"] == ["hello", "world"]


async def test_embed_with_no_texts_makes_no_http_call() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _embeddings_response([])

    service = _service_with_handler(handler)

    result = await service.embed([])

    assert result == []
    assert calls == []


async def test_embed_uses_cache_and_only_calls_api_for_misses() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = json.loads(request.content)
        return _embeddings_response([[float(len(text))] for text in body["input"]])

    cache = EmbeddingCache()
    service = _service_with_handler(handler, cache=cache)

    first = await service.embed(["hello", "world"])
    second = await service.embed(["hello", "brand-new"])

    assert first == [[5.0], [5.0]]
    assert second == [[5.0], [9.0]]
    assert calls == 2  # second call only embeds "brand-new" — "hello" was cached


async def test_embed_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API key", "code": "401"}})

    service = _service_with_handler(handler)

    with pytest.raises(
        AzureOpenAIEmbeddingServiceError, match="Azure OpenAI embedding request failed"
    ):
        await service.embed(["hello"])


async def test_embed_uses_configured_deployment_as_model() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return _embeddings_response([[0.1]])

    service = _service_with_handler(handler)

    await service.embed(["hello"])

    body = captured["body"]
    assert isinstance(body, dict)
    assert body["model"] == "embedding-deployment"
