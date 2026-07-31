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


def build_container(settings: Settings) -> ProviderContainer:
    """Builds a ProviderContainer from Settings.PROVIDER_* switches.

    Concrete provider classes don't exist yet — local providers land in
    Sprint 3 (storage/parser/embedding/vector search) and Sprint 5/8
    (repositories/identity); Azure providers land in Sprints 17-19. Until
    then this raises loudly rather than returning a half-populated
    container, so any code path that accidentally runs before providers
    exist fails at startup instead of hitting a silent AttributeError deep
    inside a service.
    """
    raise NotImplementedError(
        "Provider wiring is not implemented yet. Local providers land in "
        f"Sprint 3+ (current settings: provider_storage={settings.provider_storage!r}, "
        f"provider_vector_search={settings.provider_vector_search!r}, "
        f"provider_embedding={settings.provider_embedding!r}, "
        f"provider_llm={settings.provider_llm!r}, "
        f"provider_document_parser={settings.provider_document_parser!r}, "
        f"provider_metadata_db={settings.provider_metadata_db!r}, "
        f"provider_identity={settings.provider_identity!r})."
    )
