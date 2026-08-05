import asyncio
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.container import (
    ProviderContainer,
    _build_embedding,
    _build_identity,
    _build_llm,
    _build_parser,
    _build_storage,
    _build_vector_search,
    build_container,
)
from app.domain.exceptions import ConfigurationError
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService
from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService
from app.providers.local.local_pdf_parser_service import LocalPdfParserService
from app.providers.local.mock_identity_provider import MockIdentityProvider
from app.providers.local.ollama_embedding_service import OllamaEmbeddingService
from app.providers.local.ollama_llm_service import OllamaLLMService
from app.providers.local.openai_embedding_service import OpenAIEmbeddingService
from app.providers.local.sqlite_audit_log_repository import SqliteAuditLogRepository
from app.providers.local.sqlite_chat_history_repository import SqliteChatHistoryRepository
from app.providers.local.sqlite_document_metadata_repository import (
    SqliteDocumentMetadataRepository,
)
from app.providers.local.unimplemented_llm_service import UnimplementedLLMService


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "local_upload_dir": str(tmp_path / "uploads"),
        "local_chroma_dir": str(tmp_path / "chroma"),
        "sqlite_db_path": str(tmp_path / "app.db"),
        "openai_api_key": "test-key",
        "dev_jwt_secret": "test-secret",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_storage_provider_resolves_to_local_filesystem_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_storage="local")

    assert isinstance(_build_storage(settings), LocalFilesystemStorageService)


def test_parser_provider_resolves_to_local_pdf_parser_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_document_parser="local")

    assert isinstance(_build_parser(settings), LocalPdfParserService)


def test_embedding_provider_resolves_to_openai_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_embedding="openai")

    assert isinstance(_build_embedding(settings), OpenAIEmbeddingService)


def test_embedding_provider_raises_configuration_error_when_openai_key_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_embedding="openai", openai_api_key="")

    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        _build_embedding(settings)


def test_embedding_provider_resolves_to_ollama_without_requiring_openai_key(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_embedding="ollama", openai_api_key="")

    assert isinstance(_build_embedding(settings), OllamaEmbeddingService)


def test_vector_search_provider_resolves_to_chroma_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_vector_search="local")

    assert isinstance(_build_vector_search(settings), ChromaVectorSearchService)


def test_llm_provider_resolves_to_ollama_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_llm="ollama")

    assert isinstance(_build_llm(settings), OllamaLLMService)


def test_llm_provider_ollama_is_wired_with_retries(tmp_path: Path) -> None:
    """roadmap Sprint 14 §1/§3: the real app's Ollama providers retry
    transient failures, unlike a bare OllamaLLMService() which defaults to
    no retries (see app/providers/local/ollama_llm_service.py)."""
    settings = _settings(tmp_path, provider_llm="ollama")

    llm = _build_llm(settings)

    assert isinstance(llm, OllamaLLMService)
    assert llm._retry_attempts > 1


def test_embedding_provider_ollama_is_wired_with_retries(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_embedding="ollama")

    embedding = _build_embedding(settings)

    assert isinstance(embedding, OllamaEmbeddingService)
    assert embedding._retry_attempts > 1


def test_llm_provider_resolves_to_unimplemented_when_openai_configured(tmp_path: Path) -> None:
    """OpenAILLMService is intentionally not implemented (see CLAUDE.md —
    this project's dev environment must run fully offline via Ollama, no
    OpenAI API calls); the `openai` switch is kept for a later sprint."""
    settings = _settings(tmp_path, provider_llm="openai")

    assert isinstance(_build_llm(settings), UnimplementedLLMService)


def test_llm_provider_other_than_ollama_or_openai_raises_not_implemented(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_llm="azure")

    with pytest.raises(NotImplementedError, match="Azure"):
        _build_llm(settings)


def test_identity_provider_resolves_to_mock_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_identity="mock")

    assert isinstance(_build_identity(settings), MockIdentityProvider)


def test_identity_provider_raises_configuration_error_when_jwt_secret_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_identity="mock", dev_jwt_secret="")

    with pytest.raises(ConfigurationError, match="DEV_JWT_SECRET"):
        _build_identity(settings)


def test_identity_provider_other_than_mock_raises_not_implemented(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_identity="entra")

    with pytest.raises(NotImplementedError, match="Entra"):
        _build_identity(settings)


def test_build_container_resolves_every_field(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_embedding="openai", provider_llm="ollama")

    container = build_container(settings)

    assert isinstance(container.storage, LocalFilesystemStorageService)
    assert isinstance(container.parser, LocalPdfParserService)
    assert isinstance(container.embedding, OpenAIEmbeddingService)
    assert isinstance(container.vector_search, ChromaVectorSearchService)
    assert isinstance(container.llm, OllamaLLMService)
    assert isinstance(container.chat_history, SqliteChatHistoryRepository)
    assert isinstance(container.doc_metadata, SqliteDocumentMetadataRepository)
    assert isinstance(container.audit_log, SqliteAuditLogRepository)
    assert isinstance(container.identity, MockIdentityProvider)


def test_build_container_creates_sqlite_db_file(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    build_container(settings)

    assert Path(settings.sqlite_db_path).exists()


def test_metadata_db_provider_other_than_sqlite_raises_not_implemented(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_metadata_db="cosmos")

    with pytest.raises(NotImplementedError, match="Cosmos"):
        build_container(settings)


def test_build_container_works_when_called_from_a_running_event_loop(tmp_path: Path) -> None:
    """Regression test for a real bug: `uvicorn app.main:app` imports
    app.main (which runs build_container() via main.py's module-level
    `app = create_app()`) *from inside uvicorn's own already-running event
    loop* — it defers the app import until `Server.serve()`, itself started
    via `asyncio.run()`. pytest, by contrast, imports modules during plain
    synchronous collection, so a build_container() that only worked "outside
    any running loop" passed every test here yet raised "asyncio.run()
    cannot be called from a running event loop" (surfaced to callers as a
    503) the moment it was actually run under uvicorn. build_container()
    must not assume no loop is running."""
    settings = _settings(tmp_path)

    async def _call_from_running_loop() -> ProviderContainer:
        return build_container(settings)

    container = asyncio.run(_call_from_running_loop())

    assert isinstance(container.doc_metadata, SqliteDocumentMetadataRepository)


def test_repositories_resolved_by_build_container_are_usable(tmp_path: Path) -> None:
    """The async engine backing each repository must still work once awaited
    from a *different* event loop than build_container() itself ran in —
    e.g. built once at uvicorn startup, then used across many later
    request-handling loop iterations."""
    settings = _settings(tmp_path)
    container = build_container(settings)

    async def _exercise() -> None:
        assert await container.doc_metadata.list() == []
        assert await container.chat_history.list_sessions("alice") == []
        assert await container.audit_log.list() == []

    asyncio.run(_exercise())
