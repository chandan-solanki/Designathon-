from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.domain.exceptions import DocumentNotFoundError
from app.domain.models.document import Document, DocumentStatus
from app.providers.local.sqlite_document_metadata_repository import (
    SqliteDocumentMetadataRepository,
)
from app.providers.local.sqlite_models import build_engine, build_sessionmaker, create_all


async def _repo(tmp_path: Path) -> SqliteDocumentMetadataRepository:
    engine = build_engine(str(tmp_path / "app.db"))
    await create_all(engine)
    return SqliteDocumentMetadataRepository(build_sessionmaker(engine))


def _document(**overrides: object) -> Document:
    now = datetime.now(UTC)
    defaults: dict[str, object] = {
        "id": "doc-1",
        "filename": "policy.pdf",
        "content_type": "application/pdf",
        "storage_uri": "local://doc-1/policy.pdf",
        "acl_tags": ["Finance"],
        "status": DocumentStatus.UPLOADED,
        "uploaded_by": "alice",
        "uploaded_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return Document(**defaults)  # type: ignore[arg-type]


async def test_save_and_get_round_trips_document(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    document = _document()

    await repo.save(document)
    fetched = await repo.get(document.id)

    assert fetched.id == document.id
    assert fetched.filename == document.filename
    assert fetched.acl_tags == document.acl_tags
    assert fetched.status == DocumentStatus.UPLOADED
    assert fetched.uploaded_at.tzinfo is not None


async def test_get_missing_document_raises_document_not_found(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)

    with pytest.raises(DocumentNotFoundError):
        await repo.get("missing")


async def test_list_returns_all_documents_when_no_filter(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    await repo.save(_document(id="doc-1", acl_tags=["Finance"]))
    await repo.save(_document(id="doc-2", acl_tags=["HR"]))

    documents = await repo.list()

    assert {doc.id for doc in documents} == {"doc-1", "doc-2"}


async def test_list_filters_by_any_tag_overlap(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    await repo.save(_document(id="doc-1", acl_tags=["Finance"]))
    await repo.save(_document(id="doc-2", acl_tags=["HR"]))

    documents = await repo.list(acl_tags=["HR", "AllEmployees"])

    assert [doc.id for doc in documents] == ["doc-2"]


async def test_update_status_sets_status_and_error_message(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    document = _document()
    await repo.save(document)

    await repo.update_status(document.id, DocumentStatus.FAILED, error_message="boom")
    fetched = await repo.get(document.id)

    assert fetched.status == DocumentStatus.FAILED
    assert fetched.error_message == "boom"
    assert fetched.updated_at >= document.updated_at


async def test_update_status_missing_document_raises_document_not_found(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)

    with pytest.raises(DocumentNotFoundError):
        await repo.update_status("missing", DocumentStatus.INDEXED)


async def test_delete_removes_document(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    document = _document()
    await repo.save(document)

    await repo.delete(document.id)

    with pytest.raises(DocumentNotFoundError):
        await repo.get(document.id)


async def test_delete_missing_document_is_a_no_op(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)

    await repo.delete("missing")
