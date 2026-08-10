"""Unit tests for AzureAISearchService, built against minimal in-memory
fakes of the SearchClient/SearchIndexClient surface it actually calls.
Fakes record their call arguments (rather than re-implementing Azure's own
OData filter engine) so tests assert this module builds the right request
and parses the right response — not that Azure's query engine works,
which is Microsoft's own test surface, not ours.
"""

from collections.abc import AsyncIterator

import pytest
from azure.core.exceptions import HttpResponseError

from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SecurityFilter
from app.providers.azure.azure_ai_search_service import (
    AzureAISearchService,
    AzureAISearchServiceError,
    _build_acl_filter,
)


class _FakeSearchResultIterator:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def __aiter__(self) -> AsyncIterator[dict[str, object]]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[dict[str, object]]:
        for row in self._rows:
            yield row


class _FakeSearchClient:
    def __init__(self) -> None:
        self.documents: dict[str, dict[str, object]] = {}
        self.search_calls: list[dict[str, object]] = []
        self.delete_calls: list[list[dict[str, str]]] = []
        self.next_search_results: list[dict[str, object]] = []
        self.search_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.merge_error: Exception | None = None

    async def merge_or_upload_documents(self, documents: list[dict[str, object]]) -> None:
        if self.merge_error is not None:
            raise self.merge_error
        for document in documents:
            self.documents[str(document["id"])] = document

    async def search(self, **kwargs: object) -> _FakeSearchResultIterator:
        self.search_calls.append(kwargs)
        if self.search_error is not None:
            raise self.search_error
        return _FakeSearchResultIterator(self.next_search_results)

    async def delete_documents(self, documents: list[dict[str, str]]) -> None:
        self.delete_calls.append(documents)
        if self.delete_error is not None:
            raise self.delete_error
        for document in documents:
            self.documents.pop(document["id"], None)


class _FakeSearchIndexClient:
    def __init__(self, error: Exception | None = None) -> None:
        self.create_calls = 0
        self._error = error

    async def create_or_update_index(self, index: object) -> None:
        self.create_calls += 1
        if self._error is not None:
            raise self._error


def _service(
    client: _FakeSearchClient | None = None,
    index_client: _FakeSearchIndexClient | None = None,
) -> AzureAISearchService:
    return AzureAISearchService(
        endpoint="https://test.search.windows.net",
        api_key="test-key",
        index_name="chunks",
        client=client or _FakeSearchClient(),  # type: ignore[arg-type]
        index_client=index_client or _FakeSearchIndexClient(),  # type: ignore[arg-type]
    )


def _chunk(**overrides: object) -> EmbeddedChunk:
    defaults: dict[str, object] = {
        "id": "chunk-1",
        "document_id": "doc-1",
        "document_name": "policy.pdf",
        "text": "Remote work is allowed on Fridays.",
        "chunk_index": 0,
        "acl_tags": ["AllEmployees"],
        "page": 1,
        "section": "1. Policy",
        "embedding": [0.1, 0.2, 0.3],
    }
    defaults.update(overrides)
    return EmbeddedChunk(**defaults)  # type: ignore[arg-type]


async def test_index_upserts_chunks_and_ensures_index_first() -> None:
    client = _FakeSearchClient()
    index_client = _FakeSearchIndexClient()
    service = _service(client, index_client)
    chunk = _chunk()

    await service.index([chunk])

    assert index_client.create_calls == 1
    assert client.documents["chunk-1"]["text"] == chunk.text
    assert client.documents["chunk-1"]["acl_tags"] == ["AllEmployees"]
    assert client.documents["chunk-1"]["embedding"] == [0.1, 0.2, 0.3]


async def test_index_with_no_chunks_does_nothing() -> None:
    client = _FakeSearchClient()
    index_client = _FakeSearchIndexClient()
    service = _service(client, index_client)

    await service.index([])

    assert index_client.create_calls == 0
    assert client.documents == {}


async def test_index_is_created_only_once_across_multiple_calls() -> None:
    client = _FakeSearchClient()
    index_client = _FakeSearchIndexClient()
    service = _service(client, index_client)

    await service.index([_chunk(id="c1")])
    await service.index([_chunk(id="c2")])

    assert index_client.create_calls == 1


async def test_index_wraps_http_response_error() -> None:
    client = _FakeSearchClient()
    client.merge_error = HttpResponseError("boom")
    service = _service(client)

    with pytest.raises(AzureAISearchServiceError, match="index failed"):
        await service.index([_chunk()])


async def test_search_returns_empty_list_without_calling_azure_when_no_groups() -> None:
    client = _FakeSearchClient()
    service = _service(client)

    results = await service.search(
        query_embedding=[0.1, 0.2], acl_filter=SecurityFilter(any_of_tags=[]), top_k=5
    )

    assert results == []
    assert client.search_calls == []


async def test_search_builds_native_acl_filter_and_vector_query() -> None:
    client = _FakeSearchClient()
    service = _service(client)

    await service.search(
        query_embedding=[0.1, 0.2],
        acl_filter=SecurityFilter(any_of_tags=["Finance", "AllEmployees"]),
        top_k=3,
    )

    assert len(client.search_calls) == 1
    call = client.search_calls[0]
    assert call["search_text"] is None
    assert call["filter"] == "acl_tags/any(t: search.in(t, 'Finance,AllEmployees', ','))"
    assert call["top"] == 3
    vector_queries = call["vector_queries"]
    assert isinstance(vector_queries, list)
    assert len(vector_queries) == 1
    assert vector_queries[0].vector == [0.1, 0.2]
    assert vector_queries[0].k_nearest_neighbors == 3
    assert vector_queries[0].fields == "embedding"


async def test_search_maps_raw_rows_to_search_results() -> None:
    client = _FakeSearchClient()
    client.next_search_results = [
        {
            "id": "c1",
            "document_id": "d1",
            "document_name": "policy.pdf",
            "text": "hello",
            "page": 2,
            "section": "1. Intro",
            "@search.score": 0.87,
        }
    ]
    service = _service(client)

    results = await service.search(
        query_embedding=[0.1], acl_filter=SecurityFilter(any_of_tags=["HR"]), top_k=5
    )

    assert len(results) == 1
    result = results[0]
    assert result.chunk_id == "c1"
    assert result.document_id == "d1"
    assert result.document_name == "policy.pdf"
    assert result.text == "hello"
    assert result.score == 0.87
    assert result.page == 2
    assert result.section == "1. Intro"


async def test_search_wraps_http_response_error() -> None:
    client = _FakeSearchClient()
    client.search_error = HttpResponseError("boom")
    service = _service(client)

    with pytest.raises(AzureAISearchServiceError, match="search failed"):
        await service.search(
            query_embedding=[0.1], acl_filter=SecurityFilter(any_of_tags=["HR"]), top_k=5
        )


async def test_delete_by_document_queries_then_batch_deletes_matching_chunks() -> None:
    client = _FakeSearchClient()
    client.next_search_results = [{"id": "c1"}, {"id": "c2"}]
    service = _service(client)

    await service.delete_by_document("doc-1")

    assert client.search_calls[0]["filter"] == "document_id eq 'doc-1'"
    assert client.search_calls[0]["search_text"] == "*"
    assert client.delete_calls == [[{"id": "c1"}, {"id": "c2"}]]


async def test_delete_by_document_is_a_no_op_when_nothing_matches() -> None:
    client = _FakeSearchClient()
    client.next_search_results = []
    service = _service(client)

    await service.delete_by_document("doc-1")

    assert client.delete_calls == []


async def test_delete_by_document_escapes_single_quotes_in_document_id() -> None:
    client = _FakeSearchClient()
    service = _service(client)

    await service.delete_by_document("doc-o'brien")

    assert client.search_calls[0]["filter"] == "document_id eq 'doc-o''brien'"


def test_build_acl_filter_uses_any_tag_overlap_odata_syntax() -> None:
    expected = "acl_tags/any(t: search.in(t, 'Finance,HR', ','))"
    assert _build_acl_filter(["Finance", "HR"]) == expected


def test_build_acl_filter_escapes_single_quotes_in_tag_names() -> None:
    expected = "acl_tags/any(t: search.in(t, 'Finance''s Team', ','))"
    assert _build_acl_filter(["Finance's Team"]) == expected
