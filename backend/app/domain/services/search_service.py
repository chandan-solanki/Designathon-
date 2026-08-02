from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.search_result import SearchResult, SecurityFilter
from app.domain.services.security_filter_builder import build_filter


class SearchService:
    """Orchestrates User Query -> EmbeddingService -> VectorSearchService ->
    ACL/Security filtering -> ranked SearchResult objects (roadmap Sprint 6).
    Depends only on interfaces (plus the provider-agnostic
    security_filter_builder) — never a concrete provider. No LLM, no prompt
    assembly, no generation: that's Sprint 7's ChatService, which builds on
    top of this service (via PromptBuilder + LLMService) rather than
    replacing it.
    """

    def __init__(
        self,
        embedding: EmbeddingService,
        vector_search: VectorSearchService,
        doc_metadata: DocumentMetadataRepository,
        default_top_k: int,
        no_match_threshold: float,
    ) -> None:
        self._embedding = embedding
        self._vector_search = vector_search
        self._doc_metadata = doc_metadata
        self._default_top_k = default_top_k
        self._no_match_threshold = no_match_threshold

    async def search(self, query: str, top_k: int | None = None) -> list[SearchResult]:
        """Below-threshold candidates are dropped rather than returned, so a
        query with no genuinely relevant content naturally yields an empty
        list (roadmap §11's "no-match" behavior) without a separate branch."""
        effective_top_k = top_k if top_k is not None else self._default_top_k

        [query_embedding] = await self._embedding.embed([query])
        acl_filter = await self._build_acl_filter()
        candidates = await self._vector_search.search(
            query_embedding=query_embedding, acl_filter=acl_filter, top_k=effective_top_k
        )

        print('threshold  : ' , self._no_match_threshold)
        # print('candidates  : ' , candidates)

        return [result for result in candidates if result.score >= self._no_match_threshold]

    async def _build_acl_filter(self) -> SecurityFilter:
        """No IdentityProvider is wired yet (auth lands in Sprint 9) — until
        then the single local-dev caller is granted every ACL tag currently
        in use, mirroring the unfiltered GET /api/v1/documents behavior
        elsewhere in the pre-auth app. Once a real UserContext exists this
        becomes build_filter(user.groups)."""
        documents = await self._doc_metadata.list()
        tags = sorted({tag for document in documents for tag in document.acl_tags})
        return build_filter(tags)
