import pytest

from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.storage_service import StorageService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.document import DocumentStatus, ParsedDocument, ParsedTextBlock
from app.domain.models.search_result import SearchResult, SecurityFilter
from app.domain.services.chunking_service import ChunkingService
from app.domain.services.ingestion_service import IngestionService
from tests.support.fake_document_metadata_repository import FakeDocumentMetadataRepository


class FakeStorageService(StorageService):
    def __init__(self) -> None:
        self.uploaded: dict[str, bytes] = {}

    async def upload(self, content: bytes, path: str) -> str:
        self.uploaded[path] = content
        return f"fake://{path}"

    async def download(self, uri: str) -> bytes:
        return self.uploaded[uri.removeprefix("fake://")]

    async def delete(self, uri: str) -> None:
        self.uploaded.pop(uri.removeprefix("fake://"), None)


class FakeParserService(DocumentParserService):
    def __init__(self, result: ParsedDocument) -> None:
        self._result = result

    async def parse(self, content: bytes, filename: str) -> ParsedDocument:
        return self._result


class FakeEmbeddingService(EmbeddingService):
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[float(len(text))] for text in texts]


class ExplodingEmbeddingService(EmbeddingService):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("embedding API is down")


class FakeVectorSearchService(VectorSearchService):
    def __init__(self) -> None:
        self.indexed: list[EmbeddedChunk] = []

    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        self.indexed.extend(chunks)

    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        raise NotImplementedError

    async def delete_by_document(self, document_id: str) -> None:
        self.indexed = [chunk for chunk in self.indexed if chunk.document_id != document_id]


def _parsed_document_with_text() -> ParsedDocument:
    return ParsedDocument(
        filename="doc.pdf",
        has_extractable_text=True,
        blocks=[
            ParsedTextBlock(text="1. Purpose", page=1, is_heading=True),
            ParsedTextBlock(text="This is the purpose section body text.", page=1),
        ],
    )


async def test_ingest_happy_path_reaches_indexed_status() -> None:
    storage = FakeStorageService()
    embedder = FakeEmbeddingService()
    vector_search = FakeVectorSearchService()
    doc_metadata = FakeDocumentMetadataRepository()
    service = IngestionService(
        storage=storage,
        parser=FakeParserService(_parsed_document_with_text()),
        chunker=ChunkingService(),
        embedder=embedder,
        vector_search=vector_search,
        doc_metadata=doc_metadata,
    )

    result = await service.ingest(
        document_id="doc-1",
        filename="doc.pdf",
        content_type="application/pdf",
        content=b"%PDF-fake%",
        acl_tags=["AllEmployees"],
        uploaded_by="alice",
    )

    assert result.status == DocumentStatus.INDEXED
    assert result.storage_uri == "fake://doc-1/doc.pdf"
    assert len(vector_search.indexed) == 1
    assert vector_search.indexed[0].acl_tags == ["AllEmployees"]
    assert embedder.calls  # embedding was actually invoked


async def test_ingest_no_extractable_text_reaches_failed_status_without_embedding() -> None:
    parsed = ParsedDocument(filename="scan.pdf", has_extractable_text=False, blocks=[])
    embedder = FakeEmbeddingService()
    vector_search = FakeVectorSearchService()
    service = IngestionService(
        storage=FakeStorageService(),
        parser=FakeParserService(parsed),
        chunker=ChunkingService(),
        embedder=embedder,
        vector_search=vector_search,
        doc_metadata=FakeDocumentMetadataRepository(),
    )

    result = await service.ingest(
        document_id="doc-2",
        filename="scan.pdf",
        content_type="application/pdf",
        content=b"%PDF-fake%",
        acl_tags=["AllEmployees"],
        uploaded_by="alice",
    )

    assert result.status == DocumentStatus.FAILED
    assert result.error_message is not None
    assert "extractable text" in result.error_message
    assert embedder.calls == []
    assert vector_search.indexed == []


async def test_ingest_no_chunks_produced_reaches_failed_status() -> None:
    parsed = ParsedDocument(filename="empty.pdf", has_extractable_text=True, blocks=[])
    service = IngestionService(
        storage=FakeStorageService(),
        parser=FakeParserService(parsed),
        chunker=ChunkingService(),
        embedder=FakeEmbeddingService(),
        vector_search=FakeVectorSearchService(),
        doc_metadata=FakeDocumentMetadataRepository(),
    )

    result = await service.ingest(
        document_id="doc-4",
        filename="empty.pdf",
        content_type="application/pdf",
        content=b"%PDF-fake%",
        acl_tags=["AllEmployees"],
        uploaded_by="alice",
    )

    assert result.status == DocumentStatus.FAILED
    assert result.error_message == "No chunks produced from parsed content."


async def test_ingest_propagates_unexpected_embedder_failure_and_records_failed_status() -> None:
    doc_metadata = FakeDocumentMetadataRepository()
    service = IngestionService(
        storage=FakeStorageService(),
        parser=FakeParserService(_parsed_document_with_text()),
        chunker=ChunkingService(),
        embedder=ExplodingEmbeddingService(),
        vector_search=FakeVectorSearchService(),
        doc_metadata=doc_metadata,
    )

    with pytest.raises(RuntimeError, match="embedding API is down"):
        await service.ingest(
            document_id="doc-3",
            filename="doc.pdf",
            content_type="application/pdf",
            content=b"%PDF-fake%",
            acl_tags=["AllEmployees"],
            uploaded_by="alice",
        )

    stored = await doc_metadata.get("doc-3")
    assert stored.status == DocumentStatus.FAILED
    assert stored.error_message == "embedding API is down"


async def test_reindex_reparses_from_stored_file_and_replaces_vectors() -> None:
    storage = FakeStorageService()
    vector_search = FakeVectorSearchService()
    doc_metadata = FakeDocumentMetadataRepository()
    service = IngestionService(
        storage=storage,
        parser=FakeParserService(_parsed_document_with_text()),
        chunker=ChunkingService(),
        embedder=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=doc_metadata,
    )
    await service.ingest(
        document_id="doc-5",
        filename="doc.pdf",
        content_type="application/pdf",
        content=b"%PDF-fake%",
        acl_tags=["AllEmployees"],
        uploaded_by="alice",
    )
    assert len(vector_search.indexed) == 1
    old_chunk_id = vector_search.indexed[0].id

    result = await service.reindex("doc-5")

    assert result.status == DocumentStatus.INDEXED
    # delete_by_document() + index() replaced, rather than accumulated, the
    # document's chunks — and chunk() minted a fresh id, proving parse/chunk
    # genuinely re-ran rather than reusing the original chunks.
    assert len(vector_search.indexed) == 1
    assert vector_search.indexed[0].id != old_chunk_id


async def test_reindex_missing_document_raises_key_error() -> None:
    service = IngestionService(
        storage=FakeStorageService(),
        parser=FakeParserService(_parsed_document_with_text()),
        chunker=ChunkingService(),
        embedder=FakeEmbeddingService(),
        vector_search=FakeVectorSearchService(),
        doc_metadata=FakeDocumentMetadataRepository(),
    )

    with pytest.raises(KeyError):
        await service.reindex("missing")


async def test_reindex_propagates_failure_and_records_failed_status() -> None:
    storage = FakeStorageService()
    vector_search = FakeVectorSearchService()
    doc_metadata = FakeDocumentMetadataRepository()
    parser = FakeParserService(_parsed_document_with_text())
    working_service = IngestionService(
        storage=storage,
        parser=parser,
        chunker=ChunkingService(),
        embedder=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=doc_metadata,
    )
    await working_service.ingest(
        document_id="doc-6",
        filename="doc.pdf",
        content_type="application/pdf",
        content=b"%PDF-fake%",
        acl_tags=["AllEmployees"],
        uploaded_by="alice",
    )

    failing_service = IngestionService(
        storage=storage,
        parser=parser,
        chunker=ChunkingService(),
        embedder=ExplodingEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=doc_metadata,
    )

    with pytest.raises(RuntimeError, match="embedding API is down"):
        await failing_service.reindex("doc-6")

    stored = await doc_metadata.get("doc-6")
    assert stored.status == DocumentStatus.FAILED
