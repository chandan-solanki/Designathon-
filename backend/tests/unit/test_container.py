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
    _build_repositories,
    _build_storage,
    _build_vector_search,
    build_container,
)
from app.domain.exceptions import ConfigurationError
from app.providers.azure.azure_ai_search_service import AzureAISearchService
from app.providers.azure.azure_blob_storage import AzureBlobStorageService
from app.providers.azure.azure_document_intelligence import AzureDocumentIntelligenceService
from app.providers.azure.azure_openai_embedding_service import AzureOpenAIEmbeddingService
from app.providers.azure.azure_openai_llm_service import AzureOpenAILLMService
from app.providers.azure.cosmos_audit_repository import CosmosAuditLogRepository
from app.providers.azure.cosmos_chat_history_repository import CosmosChatHistoryRepository
from app.providers.azure.cosmos_document_repository import CosmosDocumentRepository
from app.providers.azure.entra_identity_provider import EntraIdentityProvider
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

# Fully populated so a single **overrides-based test can flip exactly one
# PROVIDER_*=azure/cosmos/entra switch without also having to spell out
# every Azure setting that switch needs — see _settings() below.
_AZURE_OPENAI_SETTINGS: dict[str, object] = {
    "azure_openai_endpoint": "https://test-resource.openai.azure.com",
    "azure_openai_api_key": "test-openai-key",
    "azure_openai_chat_deployment": "chat-deployment",
    "azure_openai_embedding_deployment": "embedding-deployment",
}
_AZURE_STORAGE_SETTINGS: dict[str, object] = {
    "azure_storage_connection_string": (
        "DefaultEndpointsProtocol=https;AccountName=test;AccountKey=dGVzdGtleQ==;"
        "EndpointSuffix=core.windows.net"
    ),
    "azure_storage_container_name": "documents",
}
_AZURE_DOCINTEL_SETTINGS: dict[str, object] = {
    "azure_docintel_endpoint": "https://test.cognitiveservices.azure.com",
    "azure_docintel_api_key": "test-docintel-key",
}
_AZURE_SEARCH_SETTINGS: dict[str, object] = {
    "azure_search_endpoint": "https://test.search.windows.net",
    "azure_search_api_key": "test-search-key",
    "azure_search_index_name": "chunks",
}
_AZURE_ENTRA_SETTINGS: dict[str, object] = {
    "azure_tenant_id": "11111111-1111-1111-1111-111111111111",
    "azure_client_id": "22222222-2222-2222-2222-222222222222",
}
_AZURE_COSMOS_SETTINGS: dict[str, object] = {
    "azure_cosmos_endpoint": "https://test.documents.azure.com:443/",
    "azure_cosmos_key": "dGVzdGtleQ==",
    "azure_cosmos_database": "ragdb",
}
_ALL_AZURE_SETTINGS: dict[str, object] = {
    **_AZURE_OPENAI_SETTINGS,
    **_AZURE_STORAGE_SETTINGS,
    **_AZURE_DOCINTEL_SETTINGS,
    **_AZURE_SEARCH_SETTINGS,
    **_AZURE_ENTRA_SETTINGS,
    **_AZURE_COSMOS_SETTINGS,
}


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


def test_storage_provider_resolves_to_azure_blob_when_configured(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, provider_storage="azure", **_AZURE_STORAGE_SETTINGS
    )

    assert isinstance(_build_storage(settings), AzureBlobStorageService)


def test_storage_provider_raises_configuration_error_when_azure_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_storage="azure")

    with pytest.raises(ConfigurationError, match="AZURE_STORAGE_CONNECTION_STRING"):
        _build_storage(settings)


def test_parser_provider_resolves_to_local_pdf_parser_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_document_parser="local")

    assert isinstance(_build_parser(settings), LocalPdfParserService)


def test_parser_provider_resolves_to_azure_document_intelligence_when_configured(
    tmp_path: Path,
) -> None:
    settings = _settings(
        tmp_path,
        provider_document_parser="azure",
        **_AZURE_DOCINTEL_SETTINGS,
    )

    assert isinstance(_build_parser(settings), AzureDocumentIntelligenceService)


def test_parser_provider_raises_configuration_error_when_azure_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_document_parser="azure")

    with pytest.raises(ConfigurationError, match="AZURE_DOCINTEL_ENDPOINT"):
        _build_parser(settings)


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


def test_embedding_provider_resolves_to_azure_openai_when_configured(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, provider_embedding="azure", **_AZURE_OPENAI_SETTINGS
    )

    assert isinstance(_build_embedding(settings), AzureOpenAIEmbeddingService)


def test_embedding_provider_raises_configuration_error_when_azure_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_embedding="azure")

    with pytest.raises(ConfigurationError, match="AZURE_OPENAI_ENDPOINT"):
        _build_embedding(settings)


def test_vector_search_provider_resolves_to_chroma_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_vector_search="local")

    assert isinstance(_build_vector_search(settings), ChromaVectorSearchService)


def test_vector_search_provider_resolves_to_azure_ai_search_when_configured(
    tmp_path: Path,
) -> None:
    settings = _settings(
        tmp_path, provider_vector_search="azure", **_AZURE_SEARCH_SETTINGS
    )

    assert isinstance(_build_vector_search(settings), AzureAISearchService)


def test_vector_search_provider_raises_configuration_error_when_azure_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_vector_search="azure")

    with pytest.raises(ConfigurationError, match="AZURE_SEARCH_ENDPOINT"):
        _build_vector_search(settings)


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


def test_llm_provider_resolves_to_azure_openai_when_configured(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, provider_llm="azure", **_AZURE_OPENAI_SETTINGS
    )

    assert isinstance(_build_llm(settings), AzureOpenAILLMService)


def test_llm_provider_raises_configuration_error_when_azure_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_llm="azure")

    with pytest.raises(ConfigurationError, match="AZURE_OPENAI_ENDPOINT"):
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


def test_identity_provider_resolves_to_entra_when_configured(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, provider_identity="entra", **_AZURE_ENTRA_SETTINGS
    )

    assert isinstance(_build_identity(settings), EntraIdentityProvider)


def test_identity_provider_raises_configuration_error_when_entra_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_identity="entra")

    with pytest.raises(ConfigurationError, match="AZURE_TENANT_ID"):
        _build_identity(settings)


def test_repositories_resolve_to_cosmos_when_configured(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, provider_metadata_db="cosmos", **_AZURE_COSMOS_SETTINGS
    )

    chat_history, doc_metadata, audit_log = _build_repositories(settings)

    assert isinstance(chat_history, CosmosChatHistoryRepository)
    assert isinstance(doc_metadata, CosmosDocumentRepository)
    assert isinstance(audit_log, CosmosAuditLogRepository)


def test_repositories_raise_configuration_error_when_cosmos_settings_missing(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, provider_metadata_db="cosmos")

    with pytest.raises(ConfigurationError, match="AZURE_COSMOS_ENDPOINT"):
        _build_repositories(settings)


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


def test_build_container_resolves_every_field_when_every_provider_is_azure(
    tmp_path: Path,
) -> None:
    """The full Sprint 15 migration: every PROVIDER_* switch flipped to its
    Azure counterpart at once, with no other code change (roadmap Sprint
    15's central success criterion). Every Azure SDK client used here
    connects lazily — none makes a real network call until an actual
    operation is invoked (see e.g. AzureBlobStorageService/
    AzureAISearchService's lazy index/container bootstrap) — so this
    resolves fully offline, the same way test_build_container_resolves_every_field
    does for local providers."""
    settings = _settings(
        tmp_path,
        provider_storage="azure",
        provider_document_parser="azure",
        provider_embedding="azure",
        provider_llm="azure",
        provider_vector_search="azure",
        provider_identity="entra",
        provider_metadata_db="cosmos",
        **_ALL_AZURE_SETTINGS,
    )

    container = build_container(settings)

    assert isinstance(container.storage, AzureBlobStorageService)
    assert isinstance(container.parser, AzureDocumentIntelligenceService)
    assert isinstance(container.embedding, AzureOpenAIEmbeddingService)
    assert isinstance(container.vector_search, AzureAISearchService)
    assert isinstance(container.llm, AzureOpenAILLMService)
    assert isinstance(container.identity, EntraIdentityProvider)
    assert isinstance(container.chat_history, CosmosChatHistoryRepository)
    assert isinstance(container.doc_metadata, CosmosDocumentRepository)
    assert isinstance(container.audit_log, CosmosAuditLogRepository)


def test_build_container_creates_sqlite_db_file(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    build_container(settings)

    assert Path(settings.sqlite_db_path).exists()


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
