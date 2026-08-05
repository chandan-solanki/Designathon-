from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.api.deps import get_container, get_ingestion_service
from app.core.container import ProviderContainer
from app.core.security import get_current_user
from app.domain.models.chat import AuditEntry
from app.domain.models.document import Document, DocumentStatus
from app.domain.models.user import UserContext
from app.domain.services.ingestion_service import IngestionService

router = APIRouter(prefix="/documents", tags=["documents"])

# Upload validation (roadmap Sprint 14 §8/§9). Extensions must match what
# LocalPdfParserService actually dispatches on (see
# app/providers/local/local_pdf_parser_service.py: ".docx" -> _parse_docx,
# everything else -> _parse_pdf) — rejecting anything else here turns what
# would otherwise be a confusing mid-pipeline parser failure into a clean
# 422 before any parsing/chunking/embedding work starts.
_SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
_MAX_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024  # 50MB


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
    container: ProviderContainer, *, user_id: str, action: str, resource_id: str, detail: str
) -> None:
    await container.audit_log.append(
        AuditEntry(
            id=str(uuid4()),
            user_id=user_id,
            action=action,
            timestamp=datetime.now(UTC),
            resource_id=resource_id,
            detail=detail,
        )
    )


def _validate_upload_filename(filename: str | None) -> str:
    """Rejects a missing/unsafe/unsupported filename before any file
    content is parsed. A bare filename only — no path separators, no `.`/
    `..` — since the returned value becomes part of the on-disk storage
    path (`f"{document_id}/{filename}"`, see LocalFilesystemStorageService).
    LocalFilesystemStorageService._resolve() independently guards against
    path escape too; this is a second, earlier line of defense that also
    produces a clean 422 instead of a storage-layer ValueError."""
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=422, detail="A valid filename is required.")
    if "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=422, detail="Filename must not contain path separators."
        )
    suffix = Path(filename).suffix.lower()
    if suffix not in _SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(_SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type {suffix or '(none)'!r} — only {supported} supported.",
        )
    return filename


def _validate_upload_size(content: bytes) -> None:
    if len(content) > _MAX_UPLOAD_SIZE_BYTES:
        limit_mb = _MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=413, detail=f"File exceeds the {limit_mb}MB upload limit."
        )


@router.post("/upload", response_model=UploadResponse, status_code=201)
async def upload_document(
    file: Annotated[UploadFile, File()],
    acl_tags: Annotated[list[str], Form()],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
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
    filename = _validate_upload_filename(file.filename)

    content = await file.read()
    _validate_upload_size(content)

    document = await ingestion_service.ingest(
        document_id=str(uuid4()),
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        content=content,
        acl_tags=cleaned_tags,
        uploaded_by=current_user.user_id,
    )

    await _log_action(
        container,
        user_id=current_user.user_id,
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
    current_user: Annotated[UserContext, Depends(get_current_user)],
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
    document_id: str,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> Document:
    # DocumentMetadataRepository.get() raises DocumentNotFoundError for a
    # missing id (roadmap Sprint 14 §1) — app/api/error_handlers.py maps
    # that to a 404, so there's no local try/except needed here.
    return await container.doc_metadata.get(document_id)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: str,
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> None:
    """Removes SQLite metadata, Chroma vectors, and the stored file (see
    roadmap §18)."""
    document = await container.doc_metadata.get(document_id)

    await container.vector_search.delete_by_document(document_id)
    await container.storage.delete(document.storage_uri)
    await container.doc_metadata.delete(document_id)

    await _log_action(
        container,
        user_id=current_user.user_id,
        action="document.delete",
        resource_id=document_id,
        detail=f"filename={document.filename}",
    )


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
async def reindex_document(
    document_id: str,
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
    current_user: Annotated[UserContext, Depends(get_current_user)],
) -> ReindexResponse:
    """Read file -> Parse -> Chunk -> Embedding -> Replace vectors -> Update
    metadata, re-run from the already-stored file (see roadmap §18).
    IngestionService.reindex() itself calls doc_metadata.get() first and
    lets DocumentNotFoundError propagate for a missing id — no separate
    existence pre-check is needed here (roadmap Sprint 14 §6: removed a
    redundant repository round-trip)."""
    document = await ingestion_service.reindex(document_id)

    await _log_action(
        container,
        user_id=current_user.user_id,
        action="document.reindex",
        resource_id=document.id,
        detail=f"filename={document.filename} status={document.status.value}",
    )

    return ReindexResponse(
        document_id=document.id, filename=document.filename, status=document.status
    )
