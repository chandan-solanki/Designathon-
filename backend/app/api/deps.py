from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core.config import get_settings
from app.core.container import ProviderContainer
from app.domain.services.chunking_service import ChunkingService
from app.domain.services.ingestion_service import IngestionService
from app.domain.services.search_service import SearchService


def get_container(request: Request) -> ProviderContainer:
    """FastAPI dependency for routes that need the ProviderContainer.

    Raises 503 rather than letting a None container reach a route handler.
    """
    container: ProviderContainer | None = request.app.state.container
    if container is None:
        raise HTTPException(status_code=503, detail=request.app.state.provider_error)
    return container


@lru_cache
def _chunking_service() -> ChunkingService:
    """Stateless aside from its tiktoken encoding, which is worth loading
    once rather than per request."""
    return ChunkingService()


def get_ingestion_service(
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> IngestionService:
    return IngestionService(
        storage=container.storage,
        parser=container.parser,
        chunker=_chunking_service(),
        embedder=container.embedding,
        vector_search=container.vector_search,
        doc_metadata=container.doc_metadata,
    )


def get_search_service(
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> SearchService:
    settings = get_settings()
    return SearchService(
        embedding=container.embedding,
        vector_search=container.vector_search,
        doc_metadata=container.doc_metadata,
        default_top_k=settings.retrieval_top_k,
        no_match_threshold=settings.retrieval_no_match_threshold,
    )
