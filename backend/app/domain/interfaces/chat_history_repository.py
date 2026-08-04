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

    @abstractmethod
    async def ensure_session(self, session_id: str, user_id: str, title: str | None = None) -> None:
        """Creates the session's `chat_sessions` row on its first turn —
        stamped with `title` if given — or touches `updated_at` on every
        later turn (session bookkeeping lives here rather than in `save()`
        because `ChatMessage`/`chat_messages` carry no `user_id`, per
        roadmap §6's schema). `title` is only ever applied at creation; a
        later call with a different `title` never overwrites it — a
        session's title is fixed by its opening message, not its most
        recent one. Idempotent; safe to call once per chat turn."""
