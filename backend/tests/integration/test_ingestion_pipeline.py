import os
from pathlib import Path
from uuid import uuid4

import pytest

from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.models.document import DocumentStatus
from app.domain.services.chunking_service import ChunkingService
from app.domain.services.ingestion_service import IngestionService
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService
from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService
from app.providers.local.local_pdf_parser_service import LocalPdfParserService
from app.providers.local.openai_embedding_service import OpenAIEmbeddingService
from tests.support.fake_document_metadata_repository import FakeDocumentMetadataRepository

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"


class _EmbeddingServiceThatMustNeverBeCalled(EmbeddingService):
    """The scanned PDF has no extractable text, so IngestionService must
    short-circuit to a failed status before ever calling embed() — this
    fake makes that guarantee an actual assertion, not just an assumption,
    and lets the failure path be verified for real without any API key."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise AssertionError("embed() must not be called for a document with no extractable text")


async def test_scanned_pdf_reaches_failed_status_via_full_real_pipeline(tmp_path: Path) -> None:
    """Runs unconditionally (no API key needed): storage, parser, chunker,
    and vector search are all real local providers; only the embedder is
    a poison fake, since this path must never reach it."""
    service = IngestionService(
        storage=LocalFilesystemStorageService(base_dir=tmp_path / "uploads"),
        parser=LocalPdfParserService(),
        chunker=ChunkingService(),
        embedder=_EmbeddingServiceThatMustNeverBeCalled(),
        vector_search=ChromaVectorSearchService(persist_dir=tmp_path / "chroma"),
        doc_metadata=FakeDocumentMetadataRepository(),
    )
    content = (SAMPLE_DOCS / "onboarding_checklist_scanned.pdf").read_bytes()

    result = await service.ingest(
        document_id=str(uuid4()),
        filename="onboarding_checklist_scanned.pdf",
        content_type="application/pdf",
        content=content,
        acl_tags=["AllEmployees"],
        uploaded_by="integration-test",
    )

    assert result.status == DocumentStatus.FAILED
    assert result.error_message is not None


@pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"),
    reason=(
        "Requires a real OPENAI_API_KEY — these cases exercise the real "
        "OpenAI embedding API end to end, per roadmap §10 Sprint 4 Task 7."
    ),
)
@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("it_security_policy.pdf", "application/pdf"),
        (
            "remote_work_policy.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ],
)
async def test_text_documents_reach_indexed_status_via_full_real_pipeline(
    tmp_path: Path, filename: str, content_type: str
) -> None:
    service = IngestionService(
        storage=LocalFilesystemStorageService(base_dir=tmp_path / "uploads"),
        parser=LocalPdfParserService(),
        chunker=ChunkingService(),
        embedder=OpenAIEmbeddingService(
            api_key=os.environ["OPENAI_API_KEY"], model="text-embedding-3-small"
        ),
        vector_search=ChromaVectorSearchService(persist_dir=tmp_path / "chroma"),
        doc_metadata=FakeDocumentMetadataRepository(),
    )
    content = (SAMPLE_DOCS / filename).read_bytes()

    result = await service.ingest(
        document_id=str(uuid4()),
        filename=filename,
        content_type=content_type,
        content=content,
        acl_tags=["AllEmployees"],
        uploaded_by="integration-test",
    )

    assert result.status == DocumentStatus.INDEXED
    assert result.error_message is None
