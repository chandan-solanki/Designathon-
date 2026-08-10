"""Domain-specific exception hierarchy (roadmap Sprint 14 §1).

Every exception here is a plain stdlib `Exception` subclass — no fastapi,
no provider SDKs — so domain services and providers can raise them without
violating the domain import boundary (see
tests/unit/test_domain_import_boundary.py). `app/api/error_handlers.py`
maps each of these to an HTTP status code and a consistent JSON envelope;
routers and services never construct an HTTPException for one of these
conditions themselves — they raise the domain exception and let the
centralized handler translate it.

Provider-specific exceptions (e.g. OllamaLLMServiceError) subclass the
matching type here (e.g. LLMGenerationError) rather than a bare
RuntimeError, so a provider failure is automatically recognized by the
centralized handler with no per-provider wiring in api/error_handlers.py.
"""


class RAGError(Exception):
    """Base class for every domain-specific exception in this app."""


class NotFoundError(RAGError):
    """A requested resource does not exist (or isn't visible to the caller)."""


class DocumentNotFoundError(NotFoundError):
    def __init__(self, document_id: str) -> None:
        super().__init__(f"Document not found: {document_id}")
        self.document_id = document_id


class ConversationNotFoundError(NotFoundError):
    def __init__(self, message: str = "Chat session not found") -> None:
        super().__init__(message)


class UnauthorizedDocumentAccessError(RAGError):
    """Reserved for document-level ACL enforcement (list/get/delete/reindex
    checking the caller's groups against Document.acl_tags). Not raised
    anywhere as of Sprint 14 — see the Sprint 14 security review notes:
    those endpoints currently expose metadata (not content) to every
    authenticated user regardless of ACL tags, which is an existing,
    deliberately-unchanged behavior this sprint, not a regression it
    introduced. Defined now so the day that enforcement is added, it has
    a ready-made exception type + handler mapping (403) to raise into."""

    def __init__(self, document_id: str) -> None:
        super().__init__(f"Not authorized to access document: {document_id}")
        self.document_id = document_id


class ProviderError(RAGError):
    """Base class for failures calling out to an external/local provider
    (embedding, LLM, vector search, or the provider container itself not
    being configured). Maps to a 502/503 — the caller's request was valid,
    but a downstream dependency failed or isn't available."""


class EmbeddingProviderError(ProviderError):
    """An EmbeddingService implementation failed to embed text."""


class VectorSearchError(ProviderError):
    """A VectorSearchService implementation failed to index or query."""


class StorageProviderError(ProviderError):
    """A StorageService implementation failed to upload, download, or
    delete a file. Added for AzureBlobStorageService (roadmap Sprint 15
    §2) — LocalFilesystemStorageService has no provider API to fail
    against (plain filesystem calls), so this had no local-phase use
    until now."""


class DocumentIntelligenceError(ProviderError):
    """A DocumentParserService implementation failed to parse a document.
    Added for AzureDocumentIntelligenceService (roadmap Sprint 15 §3) —
    LocalPdfParserService's pypdf/python-docx failures were never wrapped
    (no local-phase use until now)."""


class LLMGenerationError(ProviderError):
    """An LLMService implementation failed to generate a completion."""


class ProviderUnavailableError(ProviderError):
    """The ProviderContainer isn't built (see app/main.py's provider-wiring
    fallback) or a provider switch resolves to something not implemented
    yet — the app is up, but this dependency isn't ready to serve."""


class ConfigurationError(RAGError):
    """Required configuration for the active PROVIDER_* switch is missing
    or invalid (see app/core/container.py's _build_* functions) — raised at
    container-build time so misconfiguration fails fast with a clear
    message, instead of a deep AttributeError/KeyError on first use."""
