from abc import ABC, abstractmethod

from app.domain.models.document import Document, DocumentStatus


class DocumentMetadataRepository(ABC):
    """Local: SQLite. Azure: Cosmos DB."""

    @abstractmethod
    async def save(self, document: Document) -> None:
        ...

    @abstractmethod
    async def get(self, document_id: str) -> Document:
        ...

    @abstractmethod
    async def list(self, acl_tags: list[str] | None = None) -> list[Document]:
        ...

    @abstractmethod
    async def update_status(
        self, document_id: str, status: DocumentStatus, error_message: str | None = None
    ) -> None:
        ...

    @abstractmethod
    async def delete(self, document_id: str) -> None:
        ...
