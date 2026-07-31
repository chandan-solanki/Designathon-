from abc import ABC, abstractmethod

from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SearchResult, SecurityFilter


class VectorSearchService(ABC):
    """Local: Chroma (+ BM25/RRF hybrid approximation). Azure: AI Search
    (native hybrid + semantic reranker)."""

    @abstractmethod
    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        ...

    @abstractmethod
    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        ...

    @abstractmethod
    async def delete_by_document(self, document_id: str) -> None:
        ...
