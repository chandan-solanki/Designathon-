import logging
from dataclasses import dataclass

from app.core.config import Settings
from app.domain.exceptions import ConfigurationError
from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.identity_provider import IdentityProvider
from app.domain.interfaces.llm_service import LLMService
from app.domain.interfaces.storage_service import StorageService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.providers.local import sqlite_models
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

logger = logging.getLogger(__name__)

# Retry policy for the real app's Ollama providers (roadmap Sprint 14 §1/§3)
# — a dropped connection or timeout gets 3 attempts with exponential backoff
# before failing the request. Unit tests construct these providers directly
# and don't pass these, so they keep the attempts=1 (no-retry) default.
_OLLAMA_RETRY_ATTEMPTS = 3
_OLLAMA_RETRY_BASE_DELAY_SECONDS = 0.5


@dataclass
class ProviderContainer:
    """The one runtime object graph. Routers depend on these interface types
    only, never on a concrete provider class (see roadmap §4)."""

    storage: StorageService
    parser: DocumentParserService
    embedding: EmbeddingService
    vector_search: VectorSearchService
    llm: LLMService
    identity: IdentityProvider
    chat_history: ChatHistoryRepository
    doc_metadata: DocumentMetadataRepository
    audit_log: AuditLogRepository


def _build_storage(settings: Settings) -> StorageService:
    if settings.provider_storage == "local":
        return LocalFilesystemStorageService(base_dir=settings.local_upload_dir)
    raise NotImplementedError("AzureBlobStorageService lands in Sprint 17.")


def _build_parser(settings: Settings) -> DocumentParserService:
    if settings.provider_document_parser == "local":
        return LocalPdfParserService()
    raise NotImplementedError("AzureDocumentIntelligenceService lands in Sprint 17.")


def _build_embedding(settings: Settings) -> EmbeddingService:
    if settings.provider_embedding == "openai":
        if not settings.openai_api_key:
            raise ConfigurationError(
                "OPENAI_API_KEY must be set when PROVIDER_EMBEDDING=openai "
                "(see backend/.env.example)."
            )
        return OpenAIEmbeddingService(
            api_key=settings.openai_api_key, model=settings.openai_embedding_model
        )
    if settings.provider_embedding == "ollama":
        return OllamaEmbeddingService(
            base_url=settings.ollama_base_url,
            model=settings.ollama_embedding_model,
            retry_attempts=_OLLAMA_RETRY_ATTEMPTS,
            retry_base_delay_seconds=_OLLAMA_RETRY_BASE_DELAY_SECONDS,
        )
    raise NotImplementedError("AzureOpenAIEmbeddingService lands in Sprint 17.")


def _build_vector_search(settings: Settings) -> VectorSearchService:
    if settings.provider_vector_search == "local":
        return ChromaVectorSearchService(persist_dir=settings.local_chroma_dir)
    raise NotImplementedError("AzureAISearchService lands in Sprint 18.")


def _build_llm(settings: Settings) -> LLMService:
    if settings.provider_llm == "ollama":
        return OllamaLLMService(
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            retry_attempts=_OLLAMA_RETRY_ATTEMPTS,
            retry_base_delay_seconds=_OLLAMA_RETRY_BASE_DELAY_SECONDS,
        )
    if settings.provider_llm == "openai":
        # OpenAILLMService is intentionally not implemented (see CLAUDE.md:
        # this project's dev environment must run fully offline via Ollama,
        # no OpenAI API calls). The switch is kept, per roadmap §13, so a
        # later sprint can add it without touching ProviderContainer's shape.
        return UnimplementedLLMService()
    raise NotImplementedError("AzureOpenAILLMService lands in Sprint 17.")


def _build_identity(settings: Settings) -> IdentityProvider:
    if settings.provider_identity == "mock":
        if not settings.dev_jwt_secret:
            raise ConfigurationError(
                "DEV_JWT_SECRET must be set when PROVIDER_IDENTITY=mock "
                "(see backend/.env.example)."
            )
        return MockIdentityProvider(jwt_secret=settings.dev_jwt_secret)
    raise NotImplementedError("EntraIdIdentityProvider lands in Sprint 20.")


def _build_repositories(
    settings: Settings,
) -> tuple[ChatHistoryRepository, DocumentMetadataRepository, AuditLogRepository]:
    if settings.provider_metadata_db != "sqlite":
        raise NotImplementedError("Cosmos DB repositories land in Sprint 19.")

    # Schema creation runs synchronously (see create_all_sync's docstring) —
    # build_container() must work whether or not the caller already has an
    # event loop running (real uvicorn does; plain scripts/pytest don't), and
    # only a sync bootstrap is safe in both cases.
    sqlite_models.create_all_sync(settings.sqlite_db_path)
    engine = sqlite_models.build_engine(settings.sqlite_db_path)
    sessionmaker = sqlite_models.build_sessionmaker(engine)

    return (
        SqliteChatHistoryRepository(sessionmaker),
        SqliteDocumentMetadataRepository(sessionmaker),
        SqliteAuditLogRepository(sessionmaker),
    )


def build_container(settings: Settings) -> ProviderContainer:
    """Builds a ProviderContainer from Settings.PROVIDER_* switches.

    As of Sprint 9, every field resolves: storage/parser/embedding/
    vector_search (Sprint 4), chat_history/doc_metadata/audit_log (Sprint 5,
    SQLite-backed), llm (Sprint 7 — `OllamaLLMService` when
    `PROVIDER_LLM=ollama`; `PROVIDER_LLM=openai` still resolves to
    `UnimplementedLLMService` since no real OpenAI LLM call is wired yet),
    and identity (Sprint 9 — `MockIdentityProvider` when
    `PROVIDER_IDENTITY=mock`; `PROVIDER_IDENTITY=entra` raises
    NotImplementedError until Sprint 20).
    """
    logger.info(
        "Building provider container",
        extra={
            "provider_storage": settings.provider_storage,
            "provider_document_parser": settings.provider_document_parser,
            "provider_embedding": settings.provider_embedding,
            "provider_vector_search": settings.provider_vector_search,
            "provider_llm": settings.provider_llm,
            "provider_identity": settings.provider_identity,
            "provider_metadata_db": settings.provider_metadata_db,
        },
    )

    storage = _build_storage(settings)
    parser = _build_parser(settings)
    embedding = _build_embedding(settings)
    vector_search = _build_vector_search(settings)
    llm = _build_llm(settings)
    identity = _build_identity(settings)
    chat_history, doc_metadata, audit_log = _build_repositories(settings)

    logger.info("Provider container built successfully")

    return ProviderContainer(
        storage=storage,
        parser=parser,
        embedding=embedding,
        vector_search=vector_search,
        llm=llm,
        identity=identity,
        chat_history=chat_history,
        doc_metadata=doc_metadata,
        audit_log=audit_log,
    )
