import asyncio
import logging
from pathlib import Path
from typing import Any, cast

import chromadb

from app.domain.exceptions import VectorSearchError
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SearchResult, SecurityFilter

_COLLECTION_NAME = "document_chunks"
_OVER_FETCH_MULTIPLIER = 20
_MIN_CANDIDATES = 50

logger = logging.getLogger(__name__)


class ChromaVectorSearchService(VectorSearchService):
    """Local vector store: a persistent Chroma collection.

    ACL "any tag overlap" filtering (see roadmap §14 risk note) is applied
    as an application-side post-filter over an over-fetched candidate set,
    not as a native Chroma `where` clause. Chroma metadata values must be
    scalar, so acl_tags is stored as a comma-joined string; Chroma's `where`
    operators (`$eq`/`$in`/etc.) can only do exact/scalar matching and
    cannot express "this CSV field intersects with a list of groups" the
    way an Azure AI Search OData filter can. The functional guarantee is
    identical either way — unauthorized chunks never reach the caller, and
    top_k is computed only from the filtered set — just the mechanism
    differs from a literal where-clause. Azure AI Search (Sprint 18) does
    this filtering natively, server-side.

    index()/search()/delete_by_document() translate any chromadb-raised
    exception into VectorSearchError (roadmap Sprint 14 §1) so callers
    never need to know this is backed by Chroma specifically.
    """

    def __init__(self, persist_dir: str | Path) -> None:
        client = chromadb.PersistentClient(path=str(persist_dir))
        self._collection = client.get_or_create_collection(
            name=_COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
        )

    async def index(self, chunks: list[EmbeddedChunk]) -> None:
        if not chunks:
            return
        try:
            await asyncio.to_thread(self._upsert_sync, chunks)
        except Exception as exc:
            raise _wrap(exc, "index") from exc

    async def search(
        self, query_embedding: list[float], acl_filter: SecurityFilter, top_k: int
    ) -> list[SearchResult]:
        try:
            raw = await asyncio.to_thread(self._query_sync, query_embedding, top_k)
        except Exception as exc:
            raise _wrap(exc, "search") from exc
        return _to_filtered_search_results(raw, acl_filter.any_of_tags, top_k)

    async def delete_by_document(self, document_id: str) -> None:
        try:
            await asyncio.to_thread(self._collection.delete, where={"document_id": document_id})
        except Exception as exc:
            raise _wrap(exc, "delete_by_document") from exc

    def _upsert_sync(self, chunks: list[EmbeddedChunk]) -> None:
        # Chroma's stubs want list[Sequence[float] | Sequence[int]] rather than
        # list[list[float]] — structurally identical at runtime, invariant
        # generics make mypy reject it without this cast.
        embeddings = cast("Any", [chunk.embedding for chunk in chunks])
        self._collection.upsert(
            ids=[chunk.id for chunk in chunks],
            embeddings=embeddings,
            documents=[chunk.text for chunk in chunks],
            metadatas=[_to_metadata(chunk) for chunk in chunks],
        )

    def _query_sync(self, query_embedding: list[float], top_k: int) -> dict[str, Any]:
        available = self._collection.count()
        if available == 0:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        n_results = min(available, max(top_k * _OVER_FETCH_MULTIPLIER, _MIN_CANDIDATES))
        query_embeddings = cast("Any", [query_embedding])
        return cast(
            "dict[str, Any]",
            self._collection.query(query_embeddings=query_embeddings, n_results=n_results),
        )


def _wrap(exc: Exception, operation: str) -> VectorSearchError:
    logger.error(
        "Chroma %s failed", operation, exc_info=exc, extra={"provider": "chroma"}
    )
    return VectorSearchError(f"Vector search {operation} failed: {exc}")


def _to_metadata(chunk: EmbeddedChunk) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "document_id": chunk.document_id,
        "document_name": chunk.document_name,
        "chunk_index": chunk.chunk_index,
        "acl_tags": ",".join(chunk.acl_tags),
    }
    if chunk.page is not None:
        metadata["page"] = chunk.page
    if chunk.section is not None:
        metadata["section"] = chunk.section
    return metadata


def _has_any_overlap(acl_tags_csv: str, allowed_groups: list[str]) -> bool:
    if not allowed_groups:
        return False
    chunk_tags = set(acl_tags_csv.split(",")) if acl_tags_csv else set()
    return bool(chunk_tags & set(allowed_groups))


def _to_filtered_search_results(
    raw: dict[str, Any], allowed_groups: list[str], top_k: int
) -> list[SearchResult]:
    ids = raw["ids"][0]
    documents = raw["documents"][0]
    metadatas = raw["metadatas"][0]
    distances = raw["distances"][0]

    results: list[SearchResult] = []
    rows = zip(ids, documents, metadatas, distances, strict=True)
    for chunk_id, text, metadata, distance in rows:
        acl_tags_csv = str(metadata.get("acl_tags", ""))
        if not _has_any_overlap(acl_tags_csv, allowed_groups):
            continue

        results.append(
            SearchResult(
                chunk_id=chunk_id,
                document_id=str(metadata["document_id"]),
                document_name=str(metadata["document_name"]),
                text=text,
                score=1.0 - float(distance),
                page=int(metadata["page"]) if "page" in metadata else None,
                section=str(metadata["section"]) if "section" in metadata else None,
            )
        )
        if len(results) >= top_k:
            break
    return results
