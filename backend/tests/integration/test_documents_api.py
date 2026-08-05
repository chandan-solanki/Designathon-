from pathlib import Path

import pytest
from httpx import AsyncClient, Response

from app.core.container import ProviderContainer
from app.domain.exceptions import DocumentNotFoundError
from app.domain.models.search_result import SecurityFilter

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"


async def _upload(
    async_client: AsyncClient, *, filename: str, content_type: str, tags: list[str]
) -> Response:
    content = (SAMPLE_DOCS / filename).read_bytes()
    return await async_client.post(
        "/api/v1/documents/upload",
        files={"file": (filename, content, content_type)},
        data={"acl_tags": tags},
    )


async def test_upload_pdf_reaches_indexed_status(async_client: AsyncClient) -> None:
    response = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    assert response.status_code == 201
    body = response.json()
    assert body["filename"] == "it_security_policy.pdf"
    assert body["status"] == "indexed"
    assert body["document_id"]


async def test_upload_docx_reaches_indexed_status(async_client: AsyncClient) -> None:
    response = await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        tags=["HR"],
    )

    assert response.status_code == 201
    assert response.json()["status"] == "indexed"


async def test_upload_without_acl_tags_returns_422(async_client: AsyncClient) -> None:
    content = (SAMPLE_DOCS / "it_security_policy.pdf").read_bytes()

    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("it_security_policy.pdf", content, "application/pdf")},
    )

    assert response.status_code == 422


async def test_upload_with_blank_acl_tags_returns_422(async_client: AsyncClient) -> None:
    content = (SAMPLE_DOCS / "it_security_policy.pdf").read_bytes()

    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("it_security_policy.pdf", content, "application/pdf")},
        data={"acl_tags": [" ", ""]},
    )

    assert response.status_code == 422


async def test_upload_rejects_an_unsupported_file_extension(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"plain text content", "text/plain")},
        data={"acl_tags": ["AllEmployees"]},
    )

    assert response.status_code == 422
    assert "Unsupported file type" in response.json()["detail"]


async def test_upload_rejects_a_path_traversal_filename(async_client: AsyncClient) -> None:
    content = (SAMPLE_DOCS / "it_security_policy.pdf").read_bytes()

    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("../../etc/passwd.pdf", content, "application/pdf")},
        data={"acl_tags": ["AllEmployees"]},
    )

    assert response.status_code == 422


async def test_upload_records_audit_log_entry(async_client: AsyncClient) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]

    response = await async_client.get("/api/v1/admin/audit-log")

    assert response.status_code == 200
    entries = response.json()
    assert any(
        entry["action"] == "document.upload" and entry["resource_id"] == document_id
        for entry in entries
    )


async def test_list_documents_returns_summaries(async_client: AsyncClient) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.get("/api/v1/documents")

    assert response.status_code == 200
    [summary] = response.json()
    assert set(summary.keys()) == {"id", "filename", "status", "uploaded_at"}
    assert summary["filename"] == "it_security_policy.pdf"
    assert summary["status"] == "indexed"


async def test_get_document_returns_full_detail(async_client: AsyncClient) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]

    response = await async_client.get(f"/api/v1/documents/{document_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == document_id
    assert body["acl_tags"] == ["AllEmployees"]
    assert body["uploaded_by"]
    assert body["storage_uri"]


async def test_get_document_missing_returns_404(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/documents/does-not-exist")

    assert response.status_code == 404


async def test_delete_document_removes_metadata_vectors_and_file(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]
    document = await test_container.doc_metadata.get(document_id)

    response = await async_client.delete(f"/api/v1/documents/{document_id}")

    assert response.status_code == 204

    with pytest.raises(DocumentNotFoundError):
        await test_container.doc_metadata.get(document_id)

    with pytest.raises(FileNotFoundError):
        await test_container.storage.download(document.storage_uri)

    results = await test_container.vector_search.search(
        query_embedding=[0.0],
        acl_filter=SecurityFilter(any_of_tags=["AllEmployees"]),
        top_k=50,
    )
    assert all(result.document_id != document_id for result in results)

    assert (await async_client.get(f"/api/v1/documents/{document_id}")).status_code == 404


async def test_delete_missing_document_returns_404(async_client: AsyncClient) -> None:
    response = await async_client.delete("/api/v1/documents/does-not-exist")

    assert response.status_code == 404


async def test_delete_records_audit_log_entry(async_client: AsyncClient) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]

    await async_client.delete(f"/api/v1/documents/{document_id}")
    response = await async_client.get("/api/v1/admin/audit-log")

    entries = response.json()
    assert any(
        entry["action"] == "document.delete" and entry["resource_id"] == document_id
        for entry in entries
    )


async def test_reindex_document_replaces_vectors_and_updates_status(
    async_client: AsyncClient,
) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]

    response = await async_client.post(f"/api/v1/documents/{document_id}/reindex")

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"] == document_id
    assert body["status"] == "indexed"


async def test_reindex_missing_document_returns_404(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/documents/does-not-exist/reindex")

    assert response.status_code == 404


async def test_reindex_records_audit_log_entry(async_client: AsyncClient) -> None:
    upload = await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )
    document_id = upload.json()["document_id"]

    await async_client.post(f"/api/v1/documents/{document_id}/reindex")
    response = await async_client.get("/api/v1/admin/audit-log")

    entries = response.json()
    assert any(
        entry["action"] == "document.reindex" and entry["resource_id"] == document_id
        for entry in entries
    )
