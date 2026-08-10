import logging
from collections.abc import AsyncIterator
from typing import cast

import openai
from openai import AsyncAzureOpenAI, AsyncStream
from openai.types.chat import ChatCompletionChunk, ChatCompletionMessageParam

from app.domain.exceptions import LLMGenerationError
from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message

_DEFAULT_API_VERSION = "2024-10-21"
_DEFAULT_TIMEOUT_SECONDS = 60.0

# The AsyncAzureOpenAI client already retries transient failures
# internally (same rationale as OpenAIEmbeddingService, see
# app/providers/local/openai_embedding_service.py) — 3 is the SDK's own
# documented default, made explicit here rather than left implicit.
_DEFAULT_MAX_RETRIES = 3

logger = logging.getLogger(__name__)


class AzureOpenAILLMServiceError(LLMGenerationError):
    """Raised when Azure OpenAI can't be reached, the configured chat
    deployment doesn't exist, or returns a response complete()/
    stream_complete() can't use. Subclasses LLMGenerationError (see
    app/domain/exceptions.py) so a failure here is automatically
    recognized by the centralized FastAPI exception handler (502) with no
    per-provider wiring needed in app/api/error_handlers.py."""


class AzureOpenAILLMService(LLMService):
    """Azure OpenAI chat/generation provider (roadmap Sprint 15 §1).

    Same wire format as the local OllamaLLMService/UnimplementedLLMService
    slot in ProviderContainer.llm (see app/domain/interfaces/llm_service.py's
    docstring: "Local: real OpenAI API. Azure: Azure OpenAI. Same wire
    format, so the two implementations stay nearly identical") — this
    class differs from a plain OpenAI LLM service only in wrapping
    AsyncAzureOpenAI instead of AsyncOpenAI, and addressing a deployment
    name rather than a model name.

    The AsyncAzureOpenAI client already retries transient failures
    internally (configurable via `max_retries`/`timeout` below), so this
    class doesn't layer a second retry loop on top — it only translates
    whatever error survives the SDK's own retries into
    AzureOpenAILLMServiceError, so callers never need to know about
    `openai.OpenAIError` specifically.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str = _DEFAULT_API_VERSION,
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

    async def complete(self, messages: list[Message]) -> str:
        try:
            response = await self._client.chat.completions.create(
                model=self._deployment, messages=_to_payload(messages)
            )
        except openai.OpenAIError as exc:
            logger.error(
                "Azure OpenAI chat completion failed",
                exc_info=True,
                extra={"provider": "azure_openai", "deployment": self._deployment},
            )
            raise AzureOpenAILLMServiceError(
                f"Azure OpenAI chat completion failed: {exc}"
            ) from exc

        content = response.choices[0].message.content
        if not isinstance(content, str):
            raise AzureOpenAILLMServiceError(
                f"Unexpected response shape from Azure OpenAI (deployment "
                f"{self._deployment!r}): no message content."
            )
        return content

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        try:
            response = await self._client.chat.completions.create(
                model=self._deployment, messages=_to_payload(messages), stream=True
            )
            # create()'s return type is a straight Union keyed on the
            # *runtime* value of `stream`, which a plain (non-Literal)
            # `stream=True` kwarg doesn't narrow for mypy — isinstance
            # narrows it back for real, since stream=True always means an
            # AsyncStream at runtime. The explicit re-annotation (isinstance
            # alone erases the generic parameter) recovers ChatCompletionChunk
            # attribute typing for the loop body below.
            assert isinstance(response, AsyncStream)
            stream: AsyncStream[ChatCompletionChunk] = response
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except openai.OpenAIError as exc:
            logger.error(
                "Azure OpenAI chat stream failed",
                exc_info=True,
                extra={"provider": "azure_openai", "deployment": self._deployment},
            )
            raise AzureOpenAILLMServiceError(f"Azure OpenAI chat stream failed: {exc}") from exc


def _to_payload(messages: list[Message]) -> list[ChatCompletionMessageParam]:
    # openai's param TypedDicts are a closed union keyed on a literal
    # "role" tag; a plain dict built from our own Message shape is
    # structurally identical at runtime but mypy can't verify that
    # without this cast (same rationale as chroma_vector_search_service.py's
    # `cast("Any", ...)` for a similar third-party stub mismatch).
    return cast(
        "list[ChatCompletionMessageParam]",
        [{"role": message.role.value, "content": message.content} for message in messages],
    )
