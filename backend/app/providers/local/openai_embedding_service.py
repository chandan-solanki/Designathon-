import logging

import openai
from openai import AsyncOpenAI

from app.domain.exceptions import EmbeddingProviderError
from app.domain.interfaces.embedding_service import EmbeddingService
from app.providers.local._embedding_cache import EmbeddingCache

logger = logging.getLogger(__name__)


class OpenAIEmbeddingService(EmbeddingService):
    """Local embedding provider — real OpenAI API (text-embedding-3-small by
    default), not Azure. Same wire format as AzureOpenAIEmbeddingService
    (Sprint 17), so the two stay nearly identical (see roadmap §13).

    All texts not already in the content-hash cache are embedded in a
    single batched API call, never one call per text. The AsyncOpenAI
    client already retries transient failures internally (its own default
    `max_retries`), so this class doesn't layer a second retry loop on top
    — it only translates whatever error survives the SDK's own retries
    into EmbeddingProviderError (roadmap Sprint 14 §1), so callers never
    need to know about `openai.OpenAIError` specifically.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        cache: EmbeddingCache | None = None,
        client: AsyncOpenAI | None = None,
    ) -> None:
        self._client = client or AsyncOpenAI(api_key=api_key)
        self._model = model
        self._cache = cache or EmbeddingCache()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float] | None] = [self._cache.get(text) for text in texts]

        missing_indices = [index for index, result in enumerate(results) if result is None]
        if missing_indices:
            missing_texts = [texts[index] for index in missing_indices]
            try:
                response = await self._client.embeddings.create(
                    model=self._model, input=missing_texts
                )
            except openai.OpenAIError as exc:
                logger.error(
                    "OpenAI embedding request failed",
                    exc_info=True,
                    extra={"provider": "openai", "model": self._model},
                )
                raise EmbeddingProviderError(f"OpenAI embedding request failed: {exc}") from exc
            for index, embedding_data in zip(missing_indices, response.data, strict=True):
                vector = list(embedding_data.embedding)
                results[index] = vector
                self._cache.set(texts[index], vector)

        return [result for result in results if result is not None]
