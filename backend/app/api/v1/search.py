import time
from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_container, get_search_service
from app.core.container import ProviderContainer
from app.domain.models.chat import AuditEntry
from app.domain.services.search_service import SearchService

router = APIRouter(prefix="/search", tags=["search"])

# Sprint 6 has no identity provider wired (Sprint 9) — every request acts as
# this single local-dev user until auth lands, same convention as documents.py.
_LOCAL_DEV_USER_ID = "local-dev-user"


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int | None = Field(default=None, gt=0)


class SearchResultResponse(BaseModel):
    chunk_id: str
    document_id: str
    score: float
    text: str
    page_number: int | None = None
    section_heading: str | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResultResponse]


@router.post("", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    search_service: Annotated[SearchService, Depends(get_search_service)],
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> SearchResponse:
    """Query -> EmbeddingService -> VectorSearchService -> ACL filtering ->
    ranked SearchResults (see roadmap Sprint 6). No LLM call, no prompt
    assembly — pure retrieval, so there is nothing here that could
    hallucinate an answer; below-threshold/no-match queries just come back
    with an empty results list."""
    started = time.monotonic()
    results = await search_service.search(request.query, top_k=request.top_k)
    latency_ms = (time.monotonic() - started) * 1000

    await container.audit_log.append(
        AuditEntry(
            id=str(uuid4()),
            user_id=_LOCAL_DEV_USER_ID,
            action="search.query",
            timestamp=datetime.now(UTC),
            detail=f"top_k={request.top_k} result_count={len(results)}",
            query=request.query,
            retrieved_chunk_ids=[result.chunk_id for result in results],
            latency_ms=latency_ms,
        )
    )

    return SearchResponse(
        query=request.query,
        results=[
            SearchResultResponse(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                score=result.score,
                text=result.text,
                page_number=result.page,
                section_heading=result.section,
            )
            for result in results
        ],
    )
