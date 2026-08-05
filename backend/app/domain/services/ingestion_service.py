import logging
from datetime import UTC, datetime

from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.storage_service import StorageService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.document import Document, DocumentStatus
from app.domain.services.chunking_service import ChunkingService

logger = logging.getLogger(__name__)


class IngestionService:
    """Orchestrates upload -> parse -> chunk -> embed -> index -> status
    updates (see roadmap §9, §10). Depends only on interfaces (plus the
    concrete, provider-agnostic ChunkingService) — never on a specific
    local/Azure implementation."""

    def __init__(
        self,
        storage: StorageService,
        parser: DocumentParserService,
        chunker: ChunkingService,
        embedder: EmbeddingService,
        vector_search: VectorSearchService,
        doc_metadata: DocumentMetadataRepository,
    ) -> None:
        self._storage = storage
        self._parser = parser
        self._chunker = chunker
        self._embedder = embedder
        self._vector_search = vector_search
        self._doc_metadata = doc_metadata

    async def ingest(
        self,
        *,
        document_id: str,
        filename: str,
        content_type: str,
        content: bytes,
        acl_tags: list[str],
        uploaded_by: str,
    ) -> Document:
        now = datetime.now(UTC)
        document = Document(
            id=document_id,
            filename=filename,
            content_type=content_type,
            storage_uri="",
            acl_tags=acl_tags,
            status=DocumentStatus.UPLOADED,
            uploaded_by=uploaded_by,
            uploaded_at=now,
            updated_at=now,
        )
        document.storage_uri = await self._storage.upload(content, f"{document_id}/{filename}")
        await self._doc_metadata.save(document)

        try:
            await self._run_pipeline(
                document_id=document_id, filename=filename, content=content, acl_tags=acl_tags
            )
        except Exception as exc:
            logger.error(
                "Ingestion pipeline failed", exc_info=True, extra={"document_id": document_id}
            )
            await self._doc_metadata.update_status(
                document_id, DocumentStatus.FAILED, error_message=str(exc)
            )
            raise

        return await self._doc_metadata.get(document_id)

    async def reindex(self, document_id: str) -> Document:
        """Re-runs parse -> chunk -> embed -> index from the already-stored
        file (no re-upload) — see roadmap §18. Purges the document's old
        vectors before indexing the freshly parsed ones, so a reindex never
        leaves stale chunks behind if section boundaries shifted."""
        document = await self._doc_metadata.get(document_id)
        content = await self._storage.download(document.storage_uri)
        await self._vector_search.delete_by_document(document_id)

        try:
            await self._run_pipeline(
                document_id=document_id,
                filename=document.filename,
                content=content,
                acl_tags=document.acl_tags,
            )
        except Exception as exc:
            logger.error(
                "Reindex pipeline failed", exc_info=True, extra={"document_id": document_id}
            )
            await self._doc_metadata.update_status(
                document_id, DocumentStatus.FAILED, error_message=str(exc)
            )
            raise

        return await self._doc_metadata.get(document_id)

    async def _run_pipeline(
        self, *, document_id: str, filename: str, content: bytes, acl_tags: list[str]
    ) -> None:
        await self._doc_metadata.update_status(document_id, DocumentStatus.PARSING)
        parsed = await self._parser.parse(content, filename)

        if not parsed.has_extractable_text:
            logger.warning(
                "No extractable text in document", extra={"document_id": document_id}
            )
            await self._doc_metadata.update_status(
                document_id,
                DocumentStatus.FAILED,
                error_message=(
                    "No extractable text found in document (it may need OCR — "
                    "Azure Document Intelligence handles this case; see roadmap §10)."
                ),
            )
            return

        await self._doc_metadata.update_status(document_id, DocumentStatus.CHUNKING)
        chunks = self._chunker.chunk(
            document_id=document_id,
            document_name=filename,
            acl_tags=acl_tags,
            parsed_document=parsed,
        )

        if not chunks:
            logger.warning(
                "No chunks produced from parsed content", extra={"document_id": document_id}
            )
            await self._doc_metadata.update_status(
                document_id,
                DocumentStatus.FAILED,
                error_message="No chunks produced from parsed content.",
            )
            return

        await self._doc_metadata.update_status(document_id, DocumentStatus.EMBEDDING)
        embeddings = await self._embedder.embed([chunk.text for chunk in chunks])
        embedded_chunks = [
            EmbeddedChunk(**chunk.model_dump(), embedding=embedding)
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]

        await self._vector_search.index(embedded_chunks)
        await self._doc_metadata.update_status(document_id, DocumentStatus.INDEXED)
        logger.info(
            "Document indexed",
            extra={"document_id": document_id, "chunk_count": len(embedded_chunks)},
        )
