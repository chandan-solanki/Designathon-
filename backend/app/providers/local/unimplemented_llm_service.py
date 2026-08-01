from collections.abc import AsyncIterator

from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message

_MESSAGE = "OpenAILLMService lands in Sprint 7."


class UnimplementedLLMService(LLMService):
    """Placeholder satisfying the LLMService ABC so ProviderContainer can be
    fully constructed before a real implementation exists. Sprint 6 wires no
    route that calls this — its SearchService is pure retrieval (embed ->
    vector search -> ACL filter), no LLM. Chat/generation is explicitly out
    of scope until Sprint 7 (see roadmap §21)."""

    async def complete(self, messages: list[Message]) -> str:
        raise NotImplementedError(_MESSAGE)

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        raise NotImplementedError(_MESSAGE)
        yield ""  # pragma: no cover - makes this an async generator to match the ABC signature
