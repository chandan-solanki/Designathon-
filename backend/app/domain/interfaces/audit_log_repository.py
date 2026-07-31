from abc import ABC, abstractmethod

from app.domain.models.chat import AuditEntry


class AuditLogRepository(ABC):
    """Local: SQLite. Azure: Cosmos DB."""

    @abstractmethod
    async def append(self, entry: AuditEntry) -> None:
        ...

    @abstractmethod
    async def list(self, user_id: str | None = None, limit: int = 100) -> list[AuditEntry]:
        ...
