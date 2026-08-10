import json
from collections.abc import Callable

import httpx
import pytest
from openai import AsyncAzureOpenAI

from app.domain.models.chat import Message, MessageRole
from app.providers.azure.azure_openai_llm_service import (
    AzureOpenAILLMService,
    AzureOpenAILLMServiceError,
)

_Handler = Callable[[httpx.Request], httpx.Response]


def _service_with_handler(transport_handler: _Handler) -> AzureOpenAILLMService:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))
    client = AsyncAzureOpenAI(
        azure_endpoint="https://test-resource.openai.azure.com",
        api_key="test-key",
        api_version="2024-10-21",
        azure_deployment="chat-deployment",
        http_client=http_client,
        max_retries=0,
    )
    return AzureOpenAILLMService(
        endpoint="https://test-resource.openai.azure.com",
        api_key="test-key",
        deployment="chat-deployment",
        client=client,
    )


def _messages() -> list[Message]:
    return [
        Message(role=MessageRole.SYSTEM, content="You are helpful."),
        Message(role=MessageRole.USER, content="What is the remote work policy?"),
    ]


def _completion_response(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1,
            "model": "gpt-4o-mini",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        },
    )


async def test_complete_returns_message_content() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return _completion_response("The remote work policy allows...")

    service = _service_with_handler(handler)

    result = await service.complete(_messages())

    assert result == "The remote work policy allows..."
    assert "chat-deployment" in str(captured["url"])
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["messages"] == [
        {"role": "system", "content": "You are helpful."},
        {"role": "user", "content": "What is the remote work policy?"},
    ]


async def test_complete_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API key", "code": "401"}})

    service = _service_with_handler(handler)

    with pytest.raises(AzureOpenAILLMServiceError, match="Azure OpenAI chat completion failed"):
        await service.complete(_messages())


async def test_complete_raises_on_missing_message_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "object": "chat.completion",
                "created": 1,
                "model": "gpt-4o-mini",
                "choices": [
                    {"index": 0, "message": {"role": "assistant"}, "finish_reason": "stop"}
                ],
            },
        )

    service = _service_with_handler(handler)

    with pytest.raises(AzureOpenAILLMServiceError, match="Unexpected response shape"):
        await service.complete(_messages())


async def test_stream_complete_yields_incremental_tokens() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        lines = [
            _chunk_line("Hel"),
            _chunk_line("lo"),
            _chunk_line(None, finish_reason="stop"),
            "data: [DONE]\n",
        ]
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content="\n".join(lines).encode("utf-8"),
        )

    service = _service_with_handler(handler)

    tokens = [token async for token in service.stream_complete(_messages())]

    assert tokens == ["Hel", "lo"]


async def test_stream_complete_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom", "code": "500"}})

    service = _service_with_handler(handler)

    with pytest.raises(AzureOpenAILLMServiceError, match="Azure OpenAI chat stream failed"):
        async for _ in service.stream_complete(_messages()):
            pass


def _chunk_line(content: str | None, *, finish_reason: str | None = None) -> str:
    delta: dict[str, str] = {"content": content} if content is not None else {}
    payload = {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "gpt-4o-mini",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }
    return f"data: {json.dumps(payload)}\n"
