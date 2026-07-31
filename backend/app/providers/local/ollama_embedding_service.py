import httpx

from app.domain.interfaces.embedding_service import EmbeddingService

_DEFAULT_BASE_URL = "http://localhost:11434"
_DEFAULT_MODEL = "nomic-embed-text"
_DEFAULT_TIMEOUT_SECONDS = 30.0


class OllamaEmbeddingServiceError(RuntimeError):
    """Raised when the local Ollama server can't be reached, doesn't have
    the requested model, or returns a response embed() can't use."""


class OllamaEmbeddingService(EmbeddingService):
    """Local embedding provider using Ollama's local HTTP API — a fully
    offline, zero-cost alternative to OpenAIEmbeddingService for the local
    dev phase (see roadmap §13's local-LLM-strategy fork; OpenAI API was
    the chosen default, this is an additional option, not a replacement).

    Uses Ollama's batched `/api/embed` endpoint (one HTTP call per embed()
    invocation, not one per text), same batching discipline as
    OpenAIEmbeddingService. No caching layer — Ollama's local inference has
    no per-call API cost, so a content-hash cache buys nothing here.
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

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if any(not text.strip() for text in texts):
            raise ValueError("cannot embed empty or whitespace-only text")

        response = await self._post(texts)
        self._raise_for_status(response)
        return self._parse_embeddings(response, expected_count=len(texts))

    async def _post(self, texts: list[str]) -> httpx.Response:
        try:
            return await self._client.post(
                f"{self._base_url}/api/embed",
                json={"model": self._model, "input": texts},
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
