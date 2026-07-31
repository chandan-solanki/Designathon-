from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.container import (
    _build_embedding,
    _build_parser,
    _build_storage,
    _build_vector_search,
    build_container,
)
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService
from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService
from app.providers.local.local_pdf_parser_service import LocalPdfParserService
from app.providers.local.openai_embedding_service import OpenAIEmbeddingService


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "local_upload_dir": str(tmp_path / "uploads"),
        "local_chroma_dir": str(tmp_path / "chroma"),
        "openai_api_key": "test-key",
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


def test_vector_search_provider_resolves_to_chroma_when_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path, provider_vector_search="local")

    assert isinstance(_build_vector_search(settings), ChromaVectorSearchService)


def test_build_container_still_raises_naming_the_unwired_providers(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    with pytest.raises(NotImplementedError, match="llm"):
        build_container(settings)
