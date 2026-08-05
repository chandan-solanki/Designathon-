import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.domain.exceptions import LLMGenerationError
from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message
from app.providers.local._retry import retry_async

_DEFAULT_BASE_URL = "http://localhost:11434"
_DEFAULT_MODEL = "qwen2.5:3b"
_DEFAULT_TIMEOUT_SECONDS = 120.0

# No retries unless a caller opts in (see _retry.py) — app/core/container.py
# requests _PRODUCTION_RETRY_ATTEMPTS for the real app; unit tests get the
# attempts=1 default so they stay fast and deterministic.
_DEFAULT_RETRY_ATTEMPTS = 1
_DEFAULT_RETRY_BASE_DELAY_SECONDS = 0.5

logger = logging.getLogger(__name__)


class OllamaLLMServiceError(LLMGenerationError):
    """Raised when the local Ollama server can't be reached, doesn't have
    the requested chat model, or returns a response complete()/
    stream_complete() can't use. Subclasses LLMGenerationError (see
    app/domain/exceptions.py) so a failure here is automatically recognized
    by the centralized FastAPI exception handler (502) with no per-provider
    wiring needed in app/api/error_handlers.py."""


class OllamaLLMService(LLMService):
    """Local chat/generation provider using Ollama's local HTTP API — a
    fully offline, zero-cost alternative to an Azure/OpenAI LLMService for
    the local dev phase (CLAUDE.md: 8GB RAM / 4GB GPU rules out anything
    heavier than a small local model like qwen2.5:3b).

    Wraps Ollama's `/api/chat` endpoint only; no Ollama-specific request/
    response shape leaks past this class — callers only ever see
    `Message`/`str`/`AsyncIterator[str]`, per the LLMService ABC.

    `complete()` retries a dropped connection or timeout up to
    `retry_attempts` times with exponential backoff (roadmap Sprint 14 §1/§3)
    before giving up — a 404 (model not found) or a malformed response is
    never retried, since retrying can't fix either.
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

    async def complete(self, messages: list[Message]) -> str:
        try:
            response = await self._post(messages)
            self._raise_for_status(response)
            return self._parse_message(response)
        except OllamaLLMServiceError:
            logger.error(
                "Ollama chat completion failed",
                exc_info=True,
                extra={"provider": "ollama", "base_url": self._base_url},
            )
            raise

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        try:
            async with self._client.stream(
                "POST",
                f"{self._base_url}/api/chat",
                json=self._payload(messages, stream=True),
            ) as response:
                if response.status_code != 200:
                    body = await response.aread()
                    self._raise_for_status_text(
                        response.status_code, body.decode("utf-8", "replace")
                    )
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    content = self._parse_stream_line(line)
                    if content:
                        yield content
        except httpx.ConnectError as exc:
            logger.error(
                "Ollama stream connection failed",
                extra={"provider": "ollama", "base_url": self._base_url},
            )
            raise OllamaLLMServiceError(
                f"Ollama server unavailable at {self._base_url!r} — is it running? "
                "Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
            logger.error(
                "Ollama stream timed out", extra={"provider": "ollama", "base_url": self._base_url}
            )
            raise OllamaLLMServiceError(f"Ollama server at {self._base_url!r} timed out.") from exc

    def _payload(self, messages: list[Message], *, stream: bool) -> dict[str, object]:
        return {
            "model": self._model,
            "messages": [
                {"role": message.role.value, "content": message.content} for message in messages
            ],
            "stream": stream,
        }

    async def _post(self, messages: list[Message]) -> httpx.Response:
        try:
            return await retry_async(
                lambda: self._client.post(
                    f"{self._base_url}/api/chat",
                    json=self._payload(messages, stream=False),
                ),
                retryable_exceptions=(httpx.ConnectError, httpx.TimeoutException),
                operation_name=f"ollama.chat[{self._base_url}]",
                attempts=self._retry_attempts,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except httpx.ConnectError as exc:
            raise OllamaLLMServiceError(
                f"Ollama server unavailable at {self._base_url!r} — is it running? "
                "Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise OllamaLLMServiceError(f"Ollama server at {self._base_url!r} timed out.") from exc

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 200:
            return
        self._raise_for_status_text(response.status_code, response.text)

    def _raise_for_status_text(self, status_code: int, text: str) -> None:
        detail = _extract_error_detail(text)
        if status_code == 404:
            raise OllamaLLMServiceError(
                f"Ollama model {self._model!r} not found on {self._base_url!r} "
                f"(pull it first with `ollama pull {self._model}`): {detail}"
            )
        raise OllamaLLMServiceError(f"Ollama server returned HTTP {status_code}: {detail}")

    def _parse_message(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
            content = payload["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise OllamaLLMServiceError(
                f"Unexpected response shape from Ollama server: {response.text}"
            ) from exc
        if not isinstance(content, str):
            raise OllamaLLMServiceError(
                f"Unexpected response shape from Ollama server: {response.text}"
            )
        return content

    def _parse_stream_line(self, line: str) -> str:
        try:
            chunk = json.loads(line)
            content = chunk["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise OllamaLLMServiceError(
                f"Unexpected streamed response shape from Ollama server: {line}"
            ) from exc
        if not isinstance(content, str):
            raise OllamaLLMServiceError(
                f"Unexpected streamed response shape from Ollama server: {line}"
            )
        return content


def _extract_error_detail(text: str) -> str:
    try:
        payload = json.loads(text)
    except ValueError:
        return text
    if isinstance(payload, dict) and "error" in payload:
        return str(payload["error"])
    return text
