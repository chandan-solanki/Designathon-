from abc import ABC, abstractmethod

from app.domain.models.chat import ChatMessage, ChatSession


class ChatHistoryRepository(ABC):
    """Local: SQLite. Azure: Cosmos DB."""

    @abstractmethod
    async def get_recent(self, session_id: str, limit: int) -> list[ChatMessage]:
        ...

    @abstractmethod
    async def save(self, message: ChatMessage) -> None:
        ...

    @abstractmethod
    async def list_sessions(self, user_id: str) -> list[ChatSession]:
        ...
