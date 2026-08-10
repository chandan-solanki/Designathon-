import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes.aio import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorFilterMode, VectorizedQuery

from app.domain.exceptions import VectorSearchError
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SearchResult, SecurityFilter

_VECTOR_FIELD = "embedding"
_HNSW_ALGORITHM_NAME = "chunk-hnsw"
_VECTOR_PROFILE_NAME = "chunk-vector-profile"
_SEMANTIC_CONFIGURATION_NAME = "chunk-semantic-config"
_SELECT_FIELDS = ["id", "document_id", "document_name", "text", "page", "section"]

# text-embedding-3-small (CLAUDE.md's chosen embedding model, and Ollama's
# nomic-embed-text is 768 — see roadmap §13) produces 1536-dim vectors.
# No Settings field carries this (see roadmap Sprint 15 §9's exact env var
# list), so it's a constructor default rather than config surface; pass a
# different value explicitly if the active embedding deployment doesn't
# match text-embedding-3-small's dimensionality.
_DEFAULT_EMBEDDING_DIMENSIONS = 1536

logger = logging.getLogger(__name__)


class AzureAISearchServiceError(VectorSearchError):
    """Raised when Azure AI Search can't be reached, the configured index
    can't be created/updated, or returns a result index()/search()/
    delete_by_document() can't use. Subclasses VectorSearchError (see
    app/domain/exceptions.py) so a failure here is automatically
    recognized by the centralized FastAPI exception handler (502) with no
    per-provider wiring needed in app/api/error_handlers.py."""


class AzureAISearchService(VectorSearchService):
    """Azure AI Search-backed VectorSearchService (roadmap Sprint 15 §4) —
    the Azure counterpart to ChromaVectorSearchService.

    Security filtering is native and server-side (roadmap §4's "Remove
    Python-side ACL filtering where Azure already guarantees it"): the
    caller's allowed groups become an OData `acl_tags/any(...)` filter
    applied with `vector_filter_mode=PRE_FILTER`, so an unauthorized chunk
    is excluded from the kNN search itself, before ranking — unlike
    ChromaVectorSearchService, there is no post-fetch Python overlap
    check here, because there's nothing left for one to do. Chunks with
    no allowed groups at all (`acl_filter.any_of_tags == []`) never reach
    Azure — a request that couldn't possibly match anything is answered
    locally, matching Chroma's own `_has_any_overlap` empty-groups
    behavior without a network round trip.

    Known interface limitation, not something this sprint changes: this
    class's index() and the fields it provisions are hybrid- and
    semantic-ranking-capable (a searchable `text` field, a semantic
    configuration over `document_name`/`text`), but VectorSearchService.
    search() (see app/domain/interfaces/vector_search_service.py — frozen
    for this sprint, per its "only replace provider implementations"
    constraint) receives only a query *embedding*, never the caller's raw
    query text. True hybrid ranking (BM25 keyword relevance blended with
    vector similarity) and semantic re-ranking both need that text, so
    search() below runs as a pure vector (kNN) query — `search_text=None`
    — plus the native security filter, not a text+vector hybrid query.
    SearchService (app/domain/services/search_service.py) would need to
    forward the original query string for that, which is a domain-layer
    change out of scope here.

    The index is created (or updated to match this schema) on first use if
    it doesn't already exist — mirroring ChromaVectorSearchService's
    get_or_create_collection — so PROVIDER_VECTOR_SEARCH=azure works
    out of the box against a freshly provisioned, empty search service.
    """

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        index_name: str,
        embedding_dimensions: int = _DEFAULT_EMBEDDING_DIMENSIONS,
        client: SearchClient | None = None,
        index_client: SearchIndexClient | None = None,
    ) -> None:
        credential = AzureKeyCredential(api_key)
        self._index_name = index_name
        self._embedding_dimensions = embedding_dimensions
        self._client = client or SearchClient(endpoint, index_name, credential)
        self._index_client = index_client or SearchIndexClient(endpoint, credential)
        self._index_ready = False
        self._index_lock = asyncio.Lock()

    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        if not chunks:
            return
        await self._ensure_index()
        try:
            await self._client.merge_or_upload_documents(
                [_to_search_document(chunk) for chunk in chunks]
            )
        except HttpResponseError as exc:
            raise _wrap(exc, "index") from exc

    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        if not acl_filter.any_of_tags:
            return []
        await self._ensure_index()

        vector_query = VectorizedQuery(
            vector=query_embedding, k_nearest_neighbors=top_k, fields=_VECTOR_FIELD
        )
        try:
            raw_results = await self._client.search(
                search_text=None,
                vector_queries=[vector_query],
                vector_filter_mode=VectorFilterMode.PRE_FILTER,
                filter=_build_acl_filter(acl_filter.any_of_tags),
                select=_SELECT_FIELDS,
                top=top_k,
            )
            return [_to_search_result(result) async for result in raw_results]
        except HttpResponseError as exc:
            raise _wrap(exc, "search") from exc

    async def delete_by_document(self, document_id: str) -> None:
        await self._ensure_index()
        try:
            chunk_ids = await self._chunk_ids_for_document(document_id)
            if not chunk_ids:
                return
            await self._client.delete_documents([{"id": chunk_id} for chunk_id in chunk_ids])
        except HttpResponseError as exc:
            raise _wrap(exc, "delete_by_document") from exc

    async def _chunk_ids_for_document(self, document_id: str) -> list[str]:
        escaped = document_id.replace("'", "''")
        results = await self._client.search(
            search_text="*", filter=f"document_id eq '{escaped}'", select=["id"]
        )
        return [str(result["id"]) async for result in results]

    async def _ensure_index(self) -> None:
        if self._index_ready:
            return
        async with self._index_lock:
            if self._index_ready:
                return
            try:
                await self._index_client.create_or_update_index(
                    _build_index_schema(self._index_name, self._embedding_dimensions)
                )
            except HttpResponseError as exc:
                raise _wrap(exc, "create_index") from exc
            self._index_ready = True


def _build_index_schema(index_name: str, embedding_dimensions: int) -> SearchIndex:
    # azure-search-documents' generated stubs type SimpleField/SearchField's
    # (but not SearchableField's) `type` kwarg narrower than
    # SearchFieldDataType actually behaves at runtime (a plain
    # CaseInsensitiveEnumMeta-based enum whose .Collection() classmethod
    # returns a str, e.g. "Collection(Edm.String)" — verified directly
    # against the installed package) — a stub gap, not a real type error,
    # so each SimpleField/SearchField use below is a targeted ignore rather
    # than a cast (cast() can't suppress an error raised inside its own
    # argument expression, which is exactly where .Collection(...) is
    # called).
    fields = [
        SimpleField(
            name="id",
            type=SearchFieldDataType.String,  # type: ignore[arg-type]
            key=True,
        ),
        SimpleField(
            name="document_id",
            type=SearchFieldDataType.String,  # type: ignore[arg-type]
            filterable=True,
        ),
        SearchableField(
            name="document_name",
            type=SearchFieldDataType.String,
            filterable=True,
        ),
        SearchableField(
            name="text",
            type=SearchFieldDataType.String,
        ),
        SimpleField(
            name="chunk_index",
            type=SearchFieldDataType.Int32,  # type: ignore[arg-type]
        ),
        SimpleField(
            name="acl_tags",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),  # type: ignore[operator]
            filterable=True,
        ),
        SimpleField(
            name="page",
            type=SearchFieldDataType.Int32,  # type: ignore[arg-type]
            filterable=True,
        ),
        SearchableField(
            name="section",
            type=SearchFieldDataType.String,
            filterable=True,
        ),
        SearchField(
            name=_VECTOR_FIELD,
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),  # type: ignore[operator]
            searchable=True,
            vector_search_dimensions=embedding_dimensions,
            vector_search_profile_name=_VECTOR_PROFILE_NAME,
        ),
    ]
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name=_HNSW_ALGORITHM_NAME)],
        profiles=[
            VectorSearchProfile(
                name=_VECTOR_PROFILE_NAME, algorithm_configuration_name=_HNSW_ALGORITHM_NAME
            )
        ],
    )
    semantic_search = SemanticSearch(
        configurations=[
            SemanticConfiguration(
                name=_SEMANTIC_CONFIGURATION_NAME,
                prioritized_fields=SemanticPrioritizedFields(
                    title_field=SemanticField(field_name="document_name"),
                    content_fields=[SemanticField(field_name="text")],
                ),
            )
        ]
    )
    return SearchIndex(
        name=index_name,
        fields=fields,
        vector_search=vector_search,
        semantic_search=semantic_search,
    )


def _to_search_document(chunk: EmbeddedChunk) -> dict[str, object]:
    return {
        "id": chunk.id,
        "document_id": chunk.document_id,
        "document_name": chunk.document_name,
        "text": chunk.text,
        "chunk_index": chunk.chunk_index,
        "acl_tags": list(chunk.acl_tags),
        "page": chunk.page,
        "section": chunk.section,
        "embedding": chunk.embedding,
    }


def _to_search_result(result: Mapping[str, Any]) -> SearchResult:
    return SearchResult(
        chunk_id=str(result["id"]),
        document_id=str(result["document_id"]),
        document_name=str(result["document_name"]),
        text=str(result["text"]),
        score=float(result["@search.score"]),
        page=result.get("page"),
        section=result.get("section"),
    )


def _build_acl_filter(any_of_tags: list[str]) -> str:
    """"Any tag overlap" ACL semantics (see security_filter_builder.build_filter's
    docstring), expressed as an OData collection filter. Assumes tag names
    contain no commas — the same assumption ChromaVectorSearchService's
    comma-joined acl_tags metadata already makes."""
    escaped = ",".join(tag.replace("'", "''") for tag in any_of_tags)
    return f"acl_tags/any(t: search.in(t, '{escaped}', ','))"


def _wrap(exc: HttpResponseError, operation: str) -> AzureAISearchServiceError:
    logger.error(
        "Azure AI Search %s failed",
        operation,
        exc_info=exc,
        extra={"provider": "azure_search"},
    )
    return AzureAISearchServiceError(f"Azure AI Search {operation} failed: {exc}")
