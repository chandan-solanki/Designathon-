import json
from collections.abc import AsyncIterator

import httpx

from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message

_DEFAULT_BASE_URL = "http://localhost:11434"
_DEFAULT_MODEL = "qwen2.5:3b"
_DEFAULT_TIMEOUT_SECONDS = 120.0


class OllamaLLMServiceError(RuntimeError):
    """Raised when the local Ollama server can't be reached, doesn't have
    the requested chat model, or returns a response complete()/
    stream_complete() can't use."""


class OllamaLLMService(LLMService):
    """Local chat/generation provider using Ollama's local HTTP API — a
    fully offline, zero-cost alternative to an Azure/OpenAI LLMService for
    the local dev phase (CLAUDE.md: 8GB RAM / 4GB GPU rules out anything
    heavier than a small local model like qwen2.5:3b).

    Wraps Ollama's `/api/chat` endpoint only; no Ollama-specific request/
    response shape leaks past this class — callers only ever see
    `Message`/`str`/`AsyncIterator[str]`, per the LLMService ABC.
    """

    def __init__(
        self,
        base_url: str = _DEFAULT_BASE_URL,
        model: str = _DEFAULT_MODEL,
        client: httpx.AsyncClient | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def complete(self, messages: list[Message]) -> str:
        response = await self._post(messages)
        self._raise_for_status(response)
        return self._parse_message(response)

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
            raise OllamaLLMServiceError(
                f"Ollama server unavailable at {self._base_url!r} — is it running? "
                "Start it with `ollama serve`."
            ) from exc
        except httpx.TimeoutException as exc:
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
            return await self._client.post(
                f"{self._base_url}/api/chat",
                json=self._payload(messages, stream=False),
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
