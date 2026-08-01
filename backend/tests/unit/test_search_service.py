from datetime import UTC, datetime

from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.document import Document, DocumentStatus
from app.domain.models.search_result import SearchResult, SecurityFilter
from app.domain.services.search_service import SearchService
from tests.support.fake_document_metadata_repository import FakeDocumentMetadataRepository


class FakeEmbeddingService(EmbeddingService):
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[1.0, 0.0, 0.0] for _ in texts]


class FakeVectorSearchService(VectorSearchService):
    def __init__(self, results: list[SearchResult]) -> None:
        self._results = results
        self.calls: list[tuple[list[float], SecurityFilter, int]] = []

    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        raise NotImplementedError

    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        self.calls.append((query_embedding, acl_filter, top_k))
        return self._results

    async def delete_by_document(self, document_id: str) -> None:
        raise NotImplementedError


def _result(chunk_id: str, score: float) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        document_name="doc.pdf",
        text="some retrieved text",
        score=score,
        page=1,
        section="1. Intro",
    )


def _document(document_id: str, acl_tags: list[str]) -> Document:
    now = datetime.now(UTC)
    return Document(
        id=document_id,
        filename=f"{document_id}.pdf",
        content_type="application/pdf",
        storage_uri=f"fake://{document_id}",
        acl_tags=acl_tags,
        status=DocumentStatus.INDEXED,
        uploaded_by="alice",
        uploaded_at=now,
        updated_at=now,
    )


async def _doc_metadata(*documents: Document) -> FakeDocumentMetadataRepository:
    repo = FakeDocumentMetadataRepository()
    for document in documents:
        await repo.save(document)
    return repo


async def test_search_embeds_query_and_returns_ranked_results() -> None:
    embedding = FakeEmbeddingService()
    vector_search = FakeVectorSearchService([_result("c1", 0.9), _result("c2", 0.8)])
    doc_metadata = await _doc_metadata(_document("doc-c1", ["AllEmployees"]))
    service = SearchService(
        embedding=embedding,
        vector_search=vector_search,
        doc_metadata=doc_metadata,
        default_top_k=5,
        no_match_threshold=0.35,
    )

    results = await service.search("what is the remote work policy?")

    assert [r.chunk_id for r in results] == ["c1", "c2"]
    assert embedding.calls == [["what is the remote work policy?"]]


async def test_search_uses_default_top_k_when_not_overridden() -> None:
    vector_search = FakeVectorSearchService([])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=7,
        no_match_threshold=0.35,
    )

    await service.search("query")

    assert vector_search.calls[0][2] == 7


async def test_search_top_k_override_takes_precedence_over_default() -> None:
    vector_search = FakeVectorSearchService([])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=5,
        no_match_threshold=0.35,
    )

    await service.search("query", top_k=2)

    assert vector_search.calls[0][2] == 2


async def test_search_filters_results_below_threshold() -> None:
    vector_search = FakeVectorSearchService([_result("above", 0.5), _result("below", 0.2)])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=5,
        no_match_threshold=0.35,
    )

    results = await service.search("query")

    assert [r.chunk_id for r in results] == ["above"]


async def test_search_returns_empty_when_all_results_below_threshold() -> None:
    vector_search = FakeVectorSearchService([_result("weak", 0.1)])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=5,
        no_match_threshold=0.35,
    )

    results = await service.search("query")

    assert results == []


async def test_search_returns_empty_when_vector_search_has_no_candidates() -> None:
    vector_search = FakeVectorSearchService([])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=5,
        no_match_threshold=0.35,
    )

    results = await service.search("query about something not in the knowledge base")

    assert results == []


async def test_search_builds_acl_filter_from_every_tag_across_indexed_documents() -> None:
    vector_search = FakeVectorSearchService([])
    doc_metadata = await _doc_metadata(
        _document("doc-1", ["Finance"]), _document("doc-2", ["HR", "AllEmployees"])
    )
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=doc_metadata,
        default_top_k=5,
        no_match_threshold=0.35,
    )

    await service.search("query")

    acl_filter = vector_search.calls[0][1]
    assert acl_filter.any_of_tags == ["AllEmployees", "Finance", "HR"]


async def test_search_with_no_indexed_documents_builds_empty_acl_filter() -> None:
    vector_search = FakeVectorSearchService([])
    service = SearchService(
        embedding=FakeEmbeddingService(),
        vector_search=vector_search,
        doc_metadata=await _doc_metadata(),
        default_top_k=5,
        no_match_threshold=0.35,
    )

    await service.search("query")

    assert vector_search.calls[0][1].any_of_tags == []
