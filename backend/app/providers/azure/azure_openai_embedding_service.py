import logging

import openai
from openai import AsyncAzureOpenAI

from app.domain.exceptions import EmbeddingProviderError
from app.domain.interfaces.embedding_service import EmbeddingService
from app.providers.local._embedding_cache import EmbeddingCache

_DEFAULT_API_VERSION = "2024-10-21"
_DEFAULT_TIMEOUT_SECONDS = 30.0
_DEFAULT_MAX_RETRIES = 3

logger = logging.getLogger(__name__)


class AzureOpenAIEmbeddingServiceError(EmbeddingProviderError):
    """Raised when Azure OpenAI can't be reached, the configured embedding
    deployment doesn't exist, or returns a response embed() can't use.
    Subclasses EmbeddingProviderError (see app/domain/exceptions.py) so a
    failure here is automatically recognized by the centralized FastAPI
    exception handler (502) with no per-provider wiring needed in
    app/api/error_handlers.py."""


class AzureOpenAIEmbeddingService(EmbeddingService):
    """Azure OpenAI embedding provider (roadmap Sprint 15 §1) — the Azure
    counterpart to OpenAIEmbeddingService (see
    app/providers/local/openai_embedding_service.py), nearly identical by
    design (see app/domain/interfaces/embedding_service.py's docstring):
    same in-memory content-hash cache, same "don't double the SDK's own
    retries" rationale, same batched-call discipline (all cache misses
    embedded in one API call, never one call per text). Differs only in
    wrapping AsyncAzureOpenAI instead of AsyncOpenAI and addressing a
    deployment name rather than a model name.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str = _DEFAULT_API_VERSION,
        cache: EmbeddingCache | None = None,
        client: AsyncAzureOpenAI | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = _DEFAULT_MAX_RETRIES,
    ) -> None:
        self._deployment = deployment
        self._client = client or AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version,
            azure_deployment=deployment,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._cache = cache or EmbeddingCache()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        results: list[list[float] | None] = [self._cache.get(text) for text in texts]

        missing_indices = [index for index, result in enumerate(results) if result is None]
        if missing_indices:
            missing_texts = [texts[index] for index in missing_indices]
            try:
                response = await self._client.embeddings.create(
                    model=self._deployment, input=missing_texts
                )
            except openai.OpenAIError as exc:
                logger.error(
                    "Azure OpenAI embedding request failed",
                    exc_info=True,
                    extra={"provider": "azure_openai", "deployment": self._deployment},
                )
                raise AzureOpenAIEmbeddingServiceError(
                    f"Azure OpenAI embedding request failed: {exc}"
                ) from exc
            for index, embedding_data in zip(missing_indices, response.data, strict=True):
                vector = list(embedding_data.embedding)
                results[index] = vector
                self._cache.set(texts[index], vector)

        return [result for result in results if result is not None]
