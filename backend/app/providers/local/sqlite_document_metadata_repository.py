from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.models.document import Document, DocumentStatus
from app.providers.local._sqlite_datetime import to_aware_utc, to_naive_utc
from app.providers.local.sqlite_models import DocumentORM


class SqliteDocumentMetadataRepository(DocumentMetadataRepository):
    """SQLite-backed DocumentMetadataRepository (see roadmap §6). Azure:
    CosmosDocumentMetadataRepository (Sprint 19)."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def save(self, document: Document) -> None:
        async with self._sessionmaker() as session, session.begin():
            session.add(_to_orm(document))

    async def get(self, document_id: str) -> Document:
        async with self._sessionmaker() as session:
            orm = await session.get(DocumentORM, document_id)
        if orm is None:
            raise KeyError(document_id)
        return _to_domain(orm)

    async def list(self, acl_tags: list[str] | None = None) -> list[Document]:
        async with self._sessionmaker() as session:
            rows = (await session.execute(select(DocumentORM))).scalars().all()
        documents = [_to_domain(row) for row in rows]
        if acl_tags is None:
            return documents
        allowed = set(acl_tags)
        return [doc for doc in documents if allowed & set(doc.acl_tags)]

    async def update_status(
        self, document_id: str, status: DocumentStatus, error_message: str | None = None
    ) -> None:
        async with self._sessionmaker() as session, session.begin():
            orm = await session.get(DocumentORM, document_id)
            if orm is None:
                raise KeyError(document_id)
            orm.status = status.value
            orm.error_message = error_message
            orm.updated_at = to_naive_utc(datetime.now(UTC))

    async def delete(self, document_id: str) -> None:
        async with self._sessionmaker() as session, session.begin():
            orm = await session.get(DocumentORM, document_id)
            if orm is not None:
                await session.delete(orm)


def _to_orm(document: Document) -> DocumentORM:
    return DocumentORM(
        id=document.id,
        filename=document.filename,
        content_type=document.content_type,
        storage_uri=document.storage_uri,
        acl_tags=document.acl_tags,
        status=document.status.value,
        uploaded_by=document.uploaded_by,
        uploaded_at=to_naive_utc(document.uploaded_at),
        updated_at=to_naive_utc(document.updated_at),
        error_message=document.error_message,
    )


def _to_domain(orm: DocumentORM) -> Document:
    return Document(
        id=orm.id,
        filename=orm.filename,
        content_type=orm.content_type,
        storage_uri=orm.storage_uri,
        acl_tags=list(orm.acl_tags),
        status=DocumentStatus(orm.status),
        uploaded_by=orm.uploaded_by,
        uploaded_at=to_aware_utc(orm.uploaded_at),
        updated_at=to_aware_utc(orm.updated_at),
        error_message=orm.error_message,
    )
