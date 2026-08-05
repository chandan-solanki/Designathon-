import logging

from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.search_result import SearchResult
from app.domain.services.security_filter_builder import build_filter

logger = logging.getLogger(__name__)


class SearchService:
    """Orchestrates User Query -> EmbeddingService -> VectorSearchService ->
    ACL/Security filtering -> ranked SearchResult objects (roadmap Sprint 6).
    Depends only on interfaces (plus the provider-agnostic
    security_filter_builder) — never a concrete provider. No LLM, no prompt
    assembly, no generation: that's ChatService, which builds on top of this
    service (via PromptBuilder + LLMService) rather than replacing it.

    `groups` is a required, non-optional parameter (roadmap Sprint 9 §5) —
    there is no code path that can call search() without a caller's group
    membership, so security trimming can never be silently skipped.
    """

    def __init__(
        self,
        embedding: EmbeddingService,
        vector_search: VectorSearchService,
        default_top_k: int,
        no_match_threshold: float,
    ) -> None:
        self._embedding = embedding
        self._vector_search = vector_search
        self._default_top_k = default_top_k
        self._no_match_threshold = no_match_threshold

    async def search(
        self, query: str, groups: list[str], top_k: int | None = None
    ) -> list[SearchResult]:
        """Below-threshold candidates are dropped rather than returned, so a
        query with no genuinely relevant content naturally yields an empty
        list (roadmap §11's "no-match" behavior) without a separate branch.
        `groups` (the caller's UserContext.groups) is turned into a
        SecurityFilter and applied by VectorSearchService *before* ranking —
        an unauthorized chunk is never fetched, let alone scored, so it can
        never reach PromptBuilder/the LLM (roadmap Sprint 9 §6)."""
        effective_top_k = top_k if top_k is not None else self._default_top_k

        [query_embedding] = await self._embedding.embed([query])
        acl_filter = build_filter(groups)
        candidates = await self._vector_search.search(
            query_embedding=query_embedding, acl_filter=acl_filter, top_k=effective_top_k
        )
        results = [result for result in candidates if result.score >= self._no_match_threshold]

        logger.debug(
            "Search executed",
            extra={
                "top_k": effective_top_k,
                "candidate_count": len(candidates),
                "result_count": len(results),
            },
        )
        return results
