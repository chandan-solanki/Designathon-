from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.domain.models.chat import Message


class LLMService(ABC):
    """Local: real OpenAI API. Azure: Azure OpenAI. Same wire format, so the
    two implementations stay nearly identical (see roadmap §13)."""

    @abstractmethod
    async def complete(self, messages: list[Message]) -> str:
        """Non-streaming completion — used for query rewriting."""

    @abstractmethod
    def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        """Streaming completion — used for the chat answer."""
