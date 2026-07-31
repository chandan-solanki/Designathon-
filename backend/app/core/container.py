from dataclasses import dataclass

from app.core.config import Settings
from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.interfaces.document_parser_service import DocumentParserService
from app.domain.interfaces.embedding_service import EmbeddingService
from app.domain.interfaces.identity_provider import IdentityProvider
from app.domain.interfaces.llm_service import LLMService
from app.domain.interfaces.storage_service import StorageService
from app.domain.interfaces.vector_search_service import VectorSearchService
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService
from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService
from app.providers.local.local_pdf_parser_service import LocalPdfParserService
from app.providers.local.ollama_embedding_service import OllamaEmbeddingService
from app.providers.local.openai_embedding_service import OpenAIEmbeddingService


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
        return OpenAIEmbeddingService(
            api_key=settings.openai_api_key, model=settings.openai_embedding_model
        )
    if settings.provider_embedding == "ollama":
        return OllamaEmbeddingService(
            base_url=settings.ollama_base_url, model=settings.ollama_embedding_model
        )
    raise NotImplementedError("AzureOpenAIEmbeddingService lands in Sprint 17.")


def _build_vector_search(settings: Settings) -> VectorSearchService:
    if settings.provider_vector_search == "local":
        return ChromaVectorSearchService(persist_dir=settings.local_chroma_dir)
    raise NotImplementedError("AzureAISearchService lands in Sprint 18.")


def build_container(settings: Settings) -> ProviderContainer:
    """Builds a ProviderContainer from Settings.PROVIDER_* switches.

    As of Sprint 4, storage/parser/embedding/vector_search resolve to real
    local providers (constructed below to prove the wiring works). The
    remaining five fields — llm (Sprint 6), identity (Sprint 8), and the
    three repositories (Sprint 5) — don't exist yet, so a full
    ProviderContainer still can't be constructed. This raises loudly rather
    than returning a half-populated container, so any code path that
    accidentally runs before every provider exists fails at startup
    instead of hitting a silent AttributeError deep inside a service.
    """
    _build_storage(settings)
    _build_parser(settings)
    _build_embedding(settings)
    _build_vector_search(settings)

    raise NotImplementedError(
        "storage/parser/embedding/vector_search providers are wired "
        f"(provider_storage={settings.provider_storage!r}, "
        f"provider_document_parser={settings.provider_document_parser!r}, "
        f"provider_embedding={settings.provider_embedding!r}, "
        f"provider_vector_search={settings.provider_vector_search!r}), but "
        f"llm (provider_llm={settings.provider_llm!r}, Sprint 6), identity "
        f"(provider_identity={settings.provider_identity!r}, Sprint 8), and "
        f"chat_history/doc_metadata/audit_log "
        f"(provider_metadata_db={settings.provider_metadata_db!r}, Sprint 5) "
        "are not implemented yet."
    )
