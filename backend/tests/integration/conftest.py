from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_container
from app.core.container import ProviderContainer
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.llm_service import LLMService
from app.domain.models.chat import Message
from app.main import app
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService
from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService
from app.providers.local.local_pdf_parser_service import LocalPdfParserService
from app.providers.local.sqlite_audit_log_repository import SqliteAuditLogRepository
from app.providers.local.sqlite_chat_history_repository import SqliteChatHistoryRepository
from app.providers.local.sqlite_document_metadata_repository import (
    SqliteDocumentMetadataRepository,
)
from app.providers.local.sqlite_models import build_engine, build_sessionmaker, create_all
from app.providers.local.unimplemented_identity_provider import UnimplementedIdentityProvider


class FakeEmbeddingService(EmbeddingService):
    """Deterministic, network-free stand-in so API tests can exercise the
    real local storage/parsing/chunking/vector-search/SQLite stack without
    a live OpenAI/Ollama call — same pattern as the fake used in
    tests/unit/test_ingestion_service.py."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text))] for text in texts]


class FakeLLMService(LLMService):
    """Deterministic, network-free stand-in for chat generation (Sprint 7)
    and query rewriting (Sprint 8) — same rationale as FakeEmbeddingService
    above, so chat API tests never need a live Ollama server.

    Rewrite vs. answer-generation calls are told apart the same way a real
    provider-agnostic LLMService would have to be: by the distinct
    system-prompt wording PromptBuilder produces for each (build_rewrite_prompt
    vs. build())."""

    async def complete(self, messages: list[Message]) -> str:
        if _is_rewrite_prompt(messages):
            topic = _extract_history_topic(messages)
            latest = messages[-1].content
            return f"{topic} {latest}".strip()
        question = messages[-1].content
        return f"Grounded answer to: {question}"

    async def stream_complete(self, messages: list[Message]) -> AsyncIterator[str]:
        raise NotImplementedError
        yield ""  # pragma: no cover - makes this an async generator to match the ABC


def _is_rewrite_prompt(messages: list[Message]) -> bool:
    return "standalone" in messages[0].content.lower()


def _extract_history_topic(messages: list[Message]) -> str:
    """Best-effort stand-in for real query rewriting: reuses the first
    history turn's content as "the topic" being asked about, so a
    follow-up like "What about managers?" rewrites into something that
    still mentions the original subject — enough to prove ChatService's
    rewrite wiring end to end without needing a live LLM."""
    history_messages = messages[1:-1]
    return history_messages[0].content if history_messages else ""


async def _build_test_container(tmp_path: Path) -> ProviderContainer:
    engine = build_engine(str(tmp_path / "app.db"))
    await create_all(engine)
    sessionmaker = build_sessionmaker(engine)
    return ProviderContainer(
        storage=LocalFilesystemStorageService(base_dir=tmp_path / "uploads"),
        parser=LocalPdfParserService(),
        embedding=FakeEmbeddingService(),
        vector_search=ChromaVectorSearchService(persist_dir=tmp_path / "chroma"),
        llm=FakeLLMService(),
        identity=UnimplementedIdentityProvider(),
        chat_history=SqliteChatHistoryRepository(sessionmaker),
        doc_metadata=SqliteDocumentMetadataRepository(sessionmaker),
        audit_log=SqliteAuditLogRepository(sessionmaker),
    )


@pytest.fixture
async def test_container(tmp_path: Path) -> ProviderContainer:
    """A ProviderContainer wired to real local providers rooted at this
    test's tmp_path — isolated from the real backend/data/ the app.main
    singleton points at (see `async_client` below)."""
    return await _build_test_container(tmp_path)


@pytest.fixture
async def async_client(test_container: ProviderContainer) -> AsyncIterator[AsyncClient]:
    """Exercises the real app.main.app routing/DI graph, with get_container
    overridden to the isolated `test_container` fixture instead of the real
    .env-configured singleton (which points at backend/data/ and would
    otherwise be polluted by every test run)."""
    app.dependency_overrides[get_container] = lambda: test_container

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.pop(get_container, None)
