from app.domain.exceptions import (
    ConfigurationError,
    ConversationNotFoundError,
    DocumentNotFoundError,
    EmbeddingProviderError,
    LLMGenerationError,
    NotFoundError,
    ProviderError,
    ProviderUnavailableError,
    RAGError,
    UnauthorizedDocumentAccessError,
    VectorSearchError,
)


def test_document_not_found_error_message_includes_the_id() -> None:
    exc = DocumentNotFoundError("doc-123")

    assert "doc-123" in str(exc)
    assert exc.document_id == "doc-123"
    assert isinstance(exc, NotFoundError)
    assert isinstance(exc, RAGError)


def test_conversation_not_found_error_has_a_sensible_default_message() -> None:
    exc = ConversationNotFoundError()

    assert "not found" in str(exc).lower()
    assert isinstance(exc, NotFoundError)


def test_unauthorized_document_access_error_message_includes_the_id() -> None:
    exc = UnauthorizedDocumentAccessError("doc-456")

    assert "doc-456" in str(exc)
    assert exc.document_id == "doc-456"
    assert isinstance(exc, RAGError)


def test_provider_errors_share_a_common_base() -> None:
    for exc_type in (
        EmbeddingProviderError,
        VectorSearchError,
        LLMGenerationError,
        ProviderUnavailableError,
    ):
        exc = exc_type("boom")
        assert isinstance(exc, ProviderError)
        assert isinstance(exc, RAGError)


def test_configuration_error_is_a_rag_error() -> None:
    assert isinstance(ConfigurationError("bad config"), RAGError)
