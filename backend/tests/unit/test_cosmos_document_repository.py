from datetime import UTC, datetime

import pytest

from app.domain.exceptions import DocumentNotFoundError
from app.domain.models.document import Document, DocumentStatus
from app.providers.azure.cosmos_document_repository import CosmosDocumentRepository
from tests.support.fake_cosmos import FakeCosmosClient


def _repo(client: FakeCosmosClient | None = None) -> CosmosDocumentRepository:
    return CosmosDocumentRepository(client or FakeCosmosClient(), "ragdb")  # type: ignore[arg-type]


def _document(**overrides: object) -> Document:
    now = datetime.now(UTC)
    defaults: dict[str, object] = {
        "id": "doc-1",
        "filename": "policy.pdf",
        "content_type": "application/pdf",
        "storage_uri": "azure://doc-1/policy.pdf",
        "acl_tags": ["Finance"],
        "status": DocumentStatus.UPLOADED,
        "uploaded_by": "alice",
        "uploaded_at": now,
        "updated_at": now,
    }
    defaults.update(overrides)
    return Document(**defaults)  # type: ignore[arg-type]


async def test_save_and_get_round_trips_document() -> None:
    repo = _repo()
    document = _document()

    await repo.save(document)
    fetched = await repo.get(document.id)

    assert fetched.id == document.id
    assert fetched.filename == document.filename
    assert fetched.acl_tags == document.acl_tags
    assert fetched.status == DocumentStatus.UPLOADED
    assert fetched.uploaded_at.tzinfo is not None


async def test_get_missing_document_raises_document_not_found() -> None:
    repo = _repo()

    with pytest.raises(DocumentNotFoundError):
        await repo.get("missing")


async def test_list_returns_all_documents_when_no_filter() -> None:
    repo = _repo()
    await repo.save(_document(id="doc-1", acl_tags=["Finance"]))
    await repo.save(_document(id="doc-2", acl_tags=["HR"]))

    documents = await repo.list()

    assert {doc.id for doc in documents} == {"doc-1", "doc-2"}


async def test_list_filters_by_any_tag_overlap() -> None:
    repo = _repo()
    await repo.save(_document(id="doc-1", acl_tags=["Finance"]))
    await repo.save(_document(id="doc-2", acl_tags=["HR"]))

    documents = await repo.list(acl_tags=["HR", "AllEmployees"])

    assert [doc.id for doc in documents] == ["doc-2"]


async def test_update_status_sets_status_and_error_message() -> None:
    repo = _repo()
    document = _document()
    await repo.save(document)

    await repo.update_status(document.id, DocumentStatus.FAILED, error_message="boom")
    fetched = await repo.get(document.id)

    assert fetched.status == DocumentStatus.FAILED
    assert fetched.error_message == "boom"
    assert fetched.updated_at >= document.updated_at


async def test_update_status_missing_document_raises_document_not_found() -> None:
    repo = _repo()

    with pytest.raises(DocumentNotFoundError):
        await repo.update_status("missing", DocumentStatus.INDEXED)


async def test_delete_removes_document() -> None:
    repo = _repo()
    document = _document()
    await repo.save(document)

    await repo.delete(document.id)

    with pytest.raises(DocumentNotFoundError):
        await repo.get(document.id)


async def test_delete_missing_document_is_a_no_op() -> None:
    repo = _repo()

    await repo.delete("missing")


async def test_container_is_bootstrapped_only_once_across_calls() -> None:
    client = FakeCosmosClient()
    repo = _repo(client)

    await repo.save(_document(id="doc-1"))
    await repo.get("doc-1")
    await repo.list()

    assert client.create_database_calls == 1
    assert client.database.create_container_calls == 1
