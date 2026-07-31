from datetime import UTC, datetime

from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.models.document import Document, DocumentStatus


class FakeDocumentMetadataRepository(DocumentMetadataRepository):
    """In-memory stand-in for the real repository, which doesn't exist yet
    (SqliteDocumentMetadataRepository lands in Sprint 5). Shared by
    IngestionService's unit test and the Sprint 4 integration test."""

    def __init__(self) -> None:
        self.documents: dict[str, Document] = {}

    async def save(self, document: Document) -> None:
        self.documents[document.id] = document

    async def get(self, document_id: str) -> Document:
        return self.documents[document_id]

    async def list(self, acl_tags: list[str] | None = None) -> list[Document]:
        return list(self.documents.values())

    async def update_status(
        self, document_id: str, status: DocumentStatus, error_message: str | None = None
    ) -> None:
        current = self.documents[document_id]
        self.documents[document_id] = current.model_copy(
            update={
                "status": status,
                "error_message": error_message,
                "updated_at": datetime.now(UTC),
            }
        )

    async def delete(self, document_id: str) -> None:
        self.documents.pop(document_id, None)
