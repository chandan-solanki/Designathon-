from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import APIConnectionError, AsyncOpenAI

from app.domain.exceptions import EmbeddingProviderError
from app.providers.local.openai_embedding_service import OpenAIEmbeddingService


def _mock_client(vectors: list[list[float]]) -> tuple[AsyncOpenAI, AsyncMock]:
    response = MagicMock()
    response.data = [MagicMock(embedding=vector) for vector in vectors]
    mock_create = AsyncMock(return_value=response)

    client = MagicMock()
    client.embeddings.create = mock_create
    return cast(AsyncOpenAI, client), mock_create


async def test_embed_batches_all_texts_into_a_single_api_call() -> None:
    client, mock_create = _mock_client([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]])
    service = OpenAIEmbeddingService(
        api_key="test-key", model="text-embedding-3-small", client=client
    )

    result = await service.embed(["a", "b", "c"])

    assert result == [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
    mock_create.assert_awaited_once()
    assert mock_create.await_args is not None
    assert mock_create.await_args.kwargs["input"] == ["a", "b", "c"]


async def test_embed_skips_api_call_for_previously_seen_text() -> None:
    client, mock_create = _mock_client([[0.1, 0.2]])
    service = OpenAIEmbeddingService(
        api_key="test-key", model="text-embedding-3-small", client=client
    )

    first = await service.embed(["repeated text"])
    second = await service.embed(["repeated text"])

    assert first == second == [[0.1, 0.2]]
    mock_create.assert_awaited_once()  # second call was a cache hit, no API call


async def test_embed_only_fetches_uncached_texts_in_a_mixed_batch() -> None:
    client, mock_create = _mock_client([[0.1, 0.2]])
    service = OpenAIEmbeddingService(
        api_key="test-key", model="text-embedding-3-small", client=client
    )
    await service.embed(["already cached"])

    mock_create.reset_mock()
    response = MagicMock()
    response.data = [MagicMock(embedding=[0.9, 0.9])]
    mock_create.return_value = response

    result = await service.embed(["already cached", "new text"])

    assert result == [[0.1, 0.2], [0.9, 0.9]]
    mock_create.assert_awaited_once()
    assert mock_create.await_args is not None
    assert mock_create.await_args.kwargs["input"] == ["new text"]


async def test_embed_wraps_an_openai_sdk_failure_in_embedding_provider_error() -> None:
    mock_create = AsyncMock(
        side_effect=APIConnectionError(request=MagicMock(), message="connection failed")
    )
    client = MagicMock()
    client.embeddings.create = mock_create
    service = OpenAIEmbeddingService(
        api_key="test-key", model="text-embedding-3-small", client=cast(AsyncOpenAI, client)
    )

    with pytest.raises(EmbeddingProviderError, match="connection failed"):
        await service.embed(["hello"])


async def test_embed_with_no_texts_makes_no_api_call() -> None:
    client, mock_create = _mock_client([])
    service = OpenAIEmbeddingService(
        api_key="test-key", model="text-embedding-3-small", client=client
    )

    result = await service.embed([])

    assert result == []
    mock_create.assert_not_awaited()
