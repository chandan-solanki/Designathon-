from abc import ABC, abstractmethod

from app.domain.models.chat import AuditEntry


class AuditLogRepository(ABC):
    """Local: SQLite. Azure: Cosmos DB."""

    @abstractmethod
    async def append(self, entry: AuditEntry) -> None:
        ...

    @abstractmethod
    async def list(
        self, user_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[AuditEntry]:
        """One page of entries, newest first. `offset` skips that many of the
        most recent entries, so (limit, offset) address a stable page as long
        as nothing is appended mid-scan."""
        ...

    @abstractmethod
    async def count(self, user_id: str | None = None) -> int:
        """Total matching `user_id`, ignoring limit/offset — what a paginated
        UI needs to render "page N of M". Kept separate from `list` so callers
        that only want rows don't pay for the count."""
        ...
