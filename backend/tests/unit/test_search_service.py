from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SearchResult, SecurityFilter
from app.domain.services.search_service import SearchService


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


def _service(
    results: list[SearchResult], embedding: FakeEmbeddingService | None = None
) -> tuple[SearchService, FakeVectorSearchService]:
    vector_search = FakeVectorSearchService(results)
    service = SearchService(
        embedding=embedding or FakeEmbeddingService(),
        vector_search=vector_search,
        default_top_k=5,
        no_match_threshold=0.35,
    )
    return service, vector_search


async def test_search_embeds_query_and_returns_ranked_results() -> None:
    embedding = FakeEmbeddingService()
    service, _ = _service([_result("c1", 0.9), _result("c2", 0.8)], embedding=embedding)

    results = await service.search("what is the remote work policy?", groups=["AllEmployees"])

    assert [r.chunk_id for r in results] == ["c1", "c2"]
    assert embedding.calls == [["what is the remote work policy?"]]


async def test_search_uses_default_top_k_when_not_overridden() -> None:
    service, vector_search = _service([])

    await service.search("query", groups=["AllEmployees"])

    assert vector_search.calls[0][2] == 5


async def test_search_top_k_override_takes_precedence_over_default() -> None:
    service, vector_search = _service([])

    await service.search("query", groups=["AllEmployees"], top_k=2)

    assert vector_search.calls[0][2] == 2


async def test_search_filters_results_below_threshold() -> None:
    service, _ = _service([_result("above", 0.5), _result("below", 0.2)])

    results = await service.search("query", groups=["AllEmployees"])

    assert [r.chunk_id for r in results] == ["above"]


async def test_search_returns_empty_when_all_results_below_threshold() -> None:
    service, _ = _service([_result("weak", 0.1)])

    results = await service.search("query", groups=["AllEmployees"])

    assert results == []


async def test_search_returns_empty_when_vector_search_has_no_candidates() -> None:
    service, _ = _service([])

    results = await service.search("query about something not in the knowledge base", groups=[])

    assert results == []


async def test_search_builds_acl_filter_from_the_callers_groups() -> None:
    service, vector_search = _service([])

    await service.search("query", groups=["HR", "AllEmployees"])

    acl_filter = vector_search.calls[0][1]
    assert acl_filter.any_of_tags == ["HR", "AllEmployees"]


async def test_search_with_no_groups_builds_empty_acl_filter() -> None:
    service, vector_search = _service([])

    await service.search("query", groups=[])

    assert vector_search.calls[0][1].any_of_tags == []
