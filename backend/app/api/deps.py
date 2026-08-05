from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import get_settings
from app.core.container import ProviderContainer
from app.domain.exceptions import ProviderUnavailableError
from app.domain.services.chat_service import ChatService
from app.domain.services.chunking_service import ChunkingService
from app.domain.services.ingestion_service import IngestionService
from app.domain.services.prompt_builder import PromptBuilder
from app.domain.services.search_service import SearchService


def get_container(request: Request) -> ProviderContainer:
    """FastAPI dependency for routes that need the ProviderContainer.

    Raises ProviderUnavailableError (mapped to 503 by
    app/api/error_handlers.py) rather than letting a None container reach a
    route handler.
    """
    container: ProviderContainer | None = request.app.state.container
    if container is None:
        raise ProviderUnavailableError(request.app.state.provider_error)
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
        default_top_k=settings.retrieval_top_k,
        no_match_threshold=settings.retrieval_no_match_threshold,
    )


@lru_cache
def _prompt_builder() -> PromptBuilder:
    """Stateless and provider-agnostic — one instance is safely shared
    across requests, same rationale as _chunking_service() above."""
    return PromptBuilder()


def get_chat_service(
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> ChatService:
    settings = get_settings()
    return ChatService(
        search=get_search_service(container),
        llm=container.llm,
        chat_history=container.chat_history,
        audit_log=container.audit_log,
        prompt_builder=_prompt_builder(),
        history_max_turns=settings.history_max_turns,
        history_token_budget=settings.history_token_budget,
    )
