import logging

import httpx

from app.domain.exceptions import EmbeddingProviderError
from app.domain.interfaces.embedding_service import EmbeddingService
from app.providers.local._retry import retry_async

_DEFAULT_BASE_URL = "http://localhost:11434"
_DEFAULT_MODEL = "nomic-embed-text"
_DEFAULT_TIMEOUT_SECONDS = 30.0

# No retries unless a caller opts in (see providers/local/_retry.py) —
# app/core/container.py requests real retries for the live app; unit tests
# get the attempts=1 default so they stay fast and deterministic.
_DEFAULT_RETRY_ATTEMPTS = 1
_DEFAULT_RETRY_BASE_DELAY_SECONDS = 0.5

logger = logging.getLogger(__name__)


class OllamaEmbeddingServiceError(EmbeddingProviderError):
    """Raised when the local Ollama server can't be reached, doesn't have
    the requested model, or returns a response embed() can't use.
    Subclasses EmbeddingProviderError (see app/domain/exceptions.py) so a
    failure here is automatically recognized by the centralized FastAPI
    exception handler (502) with no per-provider wiring needed in
    app/api/error_handlers.py."""


class OllamaEmbeddingService(EmbeddingService):
    """Local embedding provider using Ollama's local HTTP API — a fully
    offline, zero-cost alternative to OpenAIEmbeddingService for the local
    dev phase (see roadmap §13's local-LLM-strategy fork; OpenAI API was
    the chosen default, this is an additional option, not a replacement).

    Uses Ollama's batched `/api/embed` endpoint (one HTTP call per embed()
    invocation, not one per text), same batching discipline as
    OpenAIEmbeddingService. No caching layer — Ollama's local inference has
    no per-call API cost, so a content-hash cache buys nothing here.

    A dropped connection or timeout is retried up to `retry_attempts` times
    with exponential backoff (roadmap Sprint 14 §1/§3) before giving up — a
    404 (model not found) or a malformed response is never retried, since
    retrying can't fix either.
    """

    def __init__(
        self,
        base_url: str = _DEFAULT_BASE_URL,
        model: str = _DEFAULT_MODEL,
        client: httpx.AsyncClient | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
        retry_attempts: int = _DEFAULT_RETRY_ATTEMPTS,
        retry_base_delay_seconds: float = _DEFAULT_RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._client = client or httpx.AsyncClient(timeout=timeout)
        self._retry_attempts = retry_attempts
        self._retry_base_delay_seconds = retry_base_delay_seconds

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("cannot embed empty or whitespace-only text")

        try:
            response = await self._post(texts)
            self._raise_for_status(response)
            return self._parse_embeddings(response, expected_count=len(texts))
        except OllamaEmbeddingServiceError:
            logger.error(
                "Ollama embedding request failed",
                exc_info=True,
                extra={"provider": "ollama", "base_url": self._base_url},
            )
            raise

    async def _post(self, texts: list[str]) -> httpx.Response:
        try:
            return await retry_async(
                lambda: self._client.post(
                    f"{self._base_url}/api/embed",
                    json={"model": self._model, "input": texts},
                ),
                retryable_exceptions=(httpx.ConnectError, httpx.TimeoutException),
                operation_name=f"ollama.embed[{self._base_url}]",
                attempts=self._retry_attempts,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except httpx.ConnectError as exc:
            raise OllamaEmbeddingServiceError(
                f"Ollama server unavailable at {self._base_url!r} — is it running? "
                "Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise OllamaEmbeddingServiceError(
                f"Ollama server at {self._base_url!r} timed out."
            ) from exc

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 200:
            return
        detail = _extract_error_detail(response)
        if response.status_code == 404:
            raise OllamaEmbeddingServiceError(
                f"Ollama model {self._model!r} not found on {self._base_url!r} "
                f"(pull it first with `ollama pull {self._model}`): {detail}"
            )
        raise OllamaEmbeddingServiceError(
            f"Ollama server returned HTTP {response.status_code}: {detail}"
        )

    def _parse_embeddings(
        self, response: httpx.Response, *, expected_count: int
    ) -> list[list[float]]:
        try:
            payload = response.json()
            embeddings = payload["embeddings"]
        except (ValueError, KeyError, TypeError) as exc:
            raise OllamaEmbeddingServiceError(
                f"Unexpected response shape from Ollama server: {response.text}"
            ) from exc

        if not isinstance(embeddings, list) or len(embeddings) != expected_count:
            actual = len(embeddings) if isinstance(embeddings, list) else "a non-list"
            raise OllamaEmbeddingServiceError(
                f"Ollama returned {actual} embedding(s) for {expected_count} input text(s)."
            )

        return [list(vector) for vector in embeddings]


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text
    if isinstance(payload, dict) and "error" in payload:
        return str(payload["error"])
    return response.text
