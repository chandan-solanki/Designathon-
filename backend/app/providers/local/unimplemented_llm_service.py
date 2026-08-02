from collections.abc import AsyncIterator

from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message

_MESSAGE = (
    "OpenAILLMService is intentionally unimplemented — this project runs fully "
    "offline via Ollama (PROVIDER_LLM=ollama, see CLAUDE.md); no OpenAI API calls."
)


class UnimplementedLLMService(LLMService):
    """Placeholder satisfying the LLMService ABC when PROVIDER_LLM=openai or
    PROVIDER_LLM=azure, so ProviderContainer can be fully constructed
    without those providers existing yet. PROVIDER_LLM=ollama (the default
    dev-environment setting, per CLAUDE.md) resolves to the real
    OllamaLLMService (Sprint 7) instead of this placeholder."""

    async def complete(self, messages: list[Message]) -> str:
        raise NotImplementedError(_MESSAGE)

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        raise NotImplementedError(_MESSAGE)
        yield ""  # pragma: no cover - makes this an async generator to match the ABC signature
