from collections.abc import AsyncIterator, Awaitable, Callable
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
from app.providers.local.mock_identity_provider import MockIdentityProvider
from app.providers.local.sqlite_audit_log_repository import SqliteAuditLogRepository
from app.providers.local.sqlite_chat_history_repository import SqliteChatHistoryRepository
from app.providers.local.sqlite_document_metadata_repository import (
    SqliteDocumentMetadataRepository,
)
from app.providers.local.sqlite_models import build_engine, build_sessionmaker, create_all

TEST_JWT_SECRET = "test-secret"

# The broadest-access seeded mock user (roadmap Sprint 9 §2) — used as the
# default identity for `async_client` so every pre-Sprint-9 test (uploads
# tagged Finance/HR/AllEmployees, chat, search, admin) keeps working
# unchanged now that every route requires authentication. Tests that care
# about ACL trimming across *different* users use `login_headers` below to
# override this per-request.
_DEFAULT_TEST_USER = "admin@example.com"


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
        # This branch only ever runs when ChatService retrieved at least one
        # chunk (see chat_service.py's `if not chunks: ... else: ...`), so a
        # trailing "[1]" is always a real, in-range marker — never a
        # fabricated reference. citation_builder.build_citations() (roadmap
        # Sprint 15) only keeps citations the answer actually cites via a
        # "[n]" marker, so a fake answer with no marker at all would silently
        # produce zero citations and break every test asserting on them.
        return f"Grounded answer to: {question} [1]"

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
        identity=MockIdentityProvider(jwt_secret=TEST_JWT_SECRET),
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
def login_headers(
    test_container: ProviderContainer,
) -> Callable[[str], Awaitable[dict[str, str]]]:
    """Factory fixture: `await login_headers("hr@example.com")` returns
    `{"Authorization": "Bearer <token>"}` for that seeded mock user (roadmap
    Sprint 9 §2), for tests that need to act as a specific user rather than
    the `async_client` default. Pass the result as `headers=` on an
    `async_client` call — httpx overrides the client's default header with
    a per-request one of the same name."""

    async def _login(email: str) -> dict[str, str]:
        token = await test_container.identity.dev_login(email)
        return {"Authorization": f"Bearer {token}"}

    return _login


@pytest.fixture
async def async_client(
    test_container: ProviderContainer,
    login_headers: Callable[[str], Awaitable[dict[str, str]]],
) -> AsyncIterator[AsyncClient]:
    """Exercises the real app.main.app routing/DI graph, with get_container
    overridden to the isolated `test_container` fixture instead of the real
    .env-configured singleton (which points at backend/data/ and would
    otherwise be polluted by every test run). Every route requires
    authentication as of Sprint 9, so this client is pre-authenticated as
    `_DEFAULT_TEST_USER` (full ACL access) — tests exercising unauthenticated
    or ACL-restricted access override/remove the Authorization header
    explicitly (see test_auth_api.py, test_security_trimming.py)."""
    app.dependency_overrides[get_container] = lambda: test_container

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        client.headers.update(await login_headers(_DEFAULT_TEST_USER))
        yield client

    app.dependency_overrides.pop(get_container, None)
