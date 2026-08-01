from datetime import UTC, datetime
from pathlib import Path

from httpx import AsyncClient, Response

from app.core.container import ProviderContainer
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.document import Document, DocumentStatus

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


async def test_search_returns_indexed_chunks_for_a_matching_query(
    async_client: AsyncClient,
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.post(
        "/api/v1/search", json={"query": "security policy", "top_k": 3}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "security policy"
    assert body["results"]
    result = body["results"][0]
    assert set(result.keys()) == {
        "chunk_id",
        "document_id",
        "score",
        "text",
        "page_number",
        "section_heading",
    }
    assert result["score"] > 0


async def test_search_respects_top_k_override(async_client: AsyncClient) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.post("/api/v1/search", json={"query": "policy", "top_k": 1})

    assert response.status_code == 200
    assert len(response.json()["results"]) <= 1


async def test_search_on_empty_corpus_returns_no_results(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/search", json={"query": "anything at all"})

    assert response.status_code == 200
    assert response.json() == {"query": "anything at all", "results": []}


async def test_search_rejects_blank_query_with_422(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/search", json={"query": ""})

    assert response.status_code == 422


async def test_search_records_audit_log_entry(async_client: AsyncClient) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    search_response = await async_client.post(
        "/api/v1/search", json={"query": "security policy", "top_k": 3}
    )
    retrieved_chunk_ids = {result["chunk_id"] for result in search_response.json()["results"]}

    audit_response = await async_client.get("/api/v1/admin/audit-log")

    entries = audit_response.json()
    search_entries = [entry for entry in entries if entry["action"] == "search.query"]
    assert len(search_entries) == 1
    entry = search_entries[0]
    assert entry["query"] == "security policy"
    assert set(entry["retrieved_chunk_ids"]) == retrieved_chunk_ids
    assert entry["latency_ms"] is not None
    assert "top_k=3" in entry["detail"]


async def test_search_only_returns_chunks_from_documents_known_to_metadata_repository(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    """No IdentityProvider is wired yet (auth lands later) — the pre-auth ACL
    filter grants access to every tag currently present in
    DocumentMetadataRepository. A chunk indexed in the vector store for a
    document the metadata repository doesn't know about must not be
    searchable, proving the ACL step is a real filter, not a pass-through."""
    known_chunk = EmbeddedChunk(
        id="known-chunk",
        document_id="doc-known",
        document_name="known.pdf",
        text="visible content about onboarding",
        chunk_index=0,
        acl_tags=["AllEmployees"],
        embedding=[42.0],
    )
    unknown_chunk = EmbeddedChunk(
        id="unknown-chunk",
        document_id="doc-unknown",
        document_name="unknown.pdf",
        text="hidden content about executive compensation",
        chunk_index=0,
        acl_tags=["Executive"],
        embedding=[42.0],
    )
    await test_container.vector_search.index([known_chunk, unknown_chunk])

    now = datetime.now(UTC)
    await test_container.doc_metadata.save(
        Document(
            id="doc-known",
            filename="known.pdf",
            content_type="application/pdf",
            storage_uri="fake://known",
            acl_tags=["AllEmployees"],
            status=DocumentStatus.INDEXED,
            uploaded_by="alice",
            uploaded_at=now,
            updated_at=now,
        )
    )
    # doc-unknown is intentionally never saved to doc_metadata.

    response = await async_client.post("/api/v1/search", json={"query": "content", "top_k": 5})

    assert response.status_code == 200
    chunk_ids = {result["chunk_id"] for result in response.json()["results"]}
    assert chunk_ids == {"known-chunk"}
