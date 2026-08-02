from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.api.deps import get_container, get_ingestion_service
from app.core.container import ProviderContainer
from app.domain.models.chat import AuditEntry
from app.domain.models.document import Document, DocumentStatus
from app.domain.services.ingestion_service import IngestionService

router = APIRouter(prefix="/documents", tags=["documents"])

# Sprint 5 has no identity provider wired (Sprint 8) — every request acts as
# this single local-dev user until auth lands.
_LOCAL_DEV_USER_ID = "local-dev-user"


class DocumentSummary(BaseModel):
    id: str
    filename: str
    status: DocumentStatus
    uploaded_at: datetime


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus


class ReindexResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus


async def _log_action(
    container: ProviderContainer, *, action: str, resource_id: str, detail: str
) -> None:
    await container.audit_log.append(
        AuditEntry(
            id=str(uuid4()),
            user_id=_LOCAL_DEV_USER_ID,
            action=action,
            timestamp=datetime.now(UTC),
            resource_id=resource_id,
            detail=detail,
        )
    )


async def _get_document_or_404(container: ProviderContainer, document_id: str) -> Document:
    try:
        return await container.doc_metadata.get(document_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Document not found") from None


@router.post("/upload", response_model=UploadResponse, status_code=201)

async def upload_document(
    file: Annotated[UploadFile, File()],
    acl_tags: Annotated[list[str], Form()],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> UploadResponse:
    """Upload -> StorageService -> DocumentMetadataRepository ->
    IngestionService -> Parser -> Chunker -> Embedding -> Vector Search
    (see roadmap §10). Runs the full pipeline synchronously so the response
    status reflects the real outcome (indexed/failed), not just "uploaded"."""
    cleaned_tags = [tag.strip() for tag in acl_tags if tag.strip()]
    if not cleaned_tags:
        raise HTTPException(
            status_code=422, detail="acl_tags is required — at least one tag must be provided."
        )

    content = await file.read()
    document = await ingestion_service.ingest(
        document_id=str(uuid4()),
        filename=file.filename or "unnamed",
        content_type=file.content_type or "application/octet-stream",
        content=content,
        acl_tags=cleaned_tags,
        uploaded_by=_LOCAL_DEV_USER_ID,
    )

    await _log_action(
        container,
        action="document.upload",
        resource_id=document.id,
        detail=f"filename={document.filename} status={document.status.value}",
    )

    return UploadResponse(
        document_id=document.id, filename=document.filename, status=document.status
    )


@router.get("", response_model=list[DocumentSummary])
async def list_documents(
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> list[DocumentSummary]:
    documents = await container.doc_metadata.list()
    return [
        DocumentSummary(
            id=document.id,
            filename=document.filename,
            status=document.status,
            uploaded_at=document.uploaded_at,
        )
        for document in documents
    ]


@router.get("/{document_id}", response_model=Document)
async def get_document(
    document_id: str, container: Annotated[ProviderContainer, Depends(get_container)]
) -> Document:
    return await _get_document_or_404(container, document_id)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: str, container: Annotated[ProviderContainer, Depends(get_container)]
) -> None:
    """Removes SQLite metadata, Chroma vectors, and the stored file (see
    roadmap §18)."""
    document = await _get_document_or_404(container, document_id)

    await container.vector_search.delete_by_document(document_id)
    await container.storage.delete(document.storage_uri)
    await container.doc_metadata.delete(document_id)

    await _log_action(
        container,
        action="document.delete",
        resource_id=document_id,
        detail=f"filename={document.filename}",
    )


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
async def reindex_document(
    document_id: str,
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> ReindexResponse:
    """Read file -> Parse -> Chunk -> Embedding -> Replace vectors -> Update
    metadata, re-run from the already-stored file (see roadmap §18)."""
    await _get_document_or_404(container, document_id)
    document = await ingestion_service.reindex(document_id)

    await _log_action(
        container,
        action="document.reindex",
        resource_id=document.id,
        detail=f"filename={document.filename} status={document.status.value}",
    )

    return ReindexResponse(
        document_id=document.id, filename=document.filename, status=document.status
    )
