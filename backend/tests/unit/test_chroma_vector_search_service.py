from pathlib import Path

import pytest

from app.domain.exceptions import VectorSearchError
from app.domain.models.chunk import EmbeddedChunk
from app.domain.models.search_result import SecurityFilter
from app.providers.local.chroma_vector_search_service import ChromaVectorSearchService


def _chunk(
    chunk_id: str,
    document_id: str,
    acl_tags: list[str],
    embedding: list[float],
    text: str = "content",
) -> EmbeddedChunk:
    return EmbeddedChunk(
        id=chunk_id,
        document_id=document_id,
        document_name=f"{document_id}.pdf",
        text=text,
        chunk_index=0,
        acl_tags=acl_tags,
        page=1,
        section="1. Section",
        embedding=embedding,
    )


async def test_index_writes_chunk_retrievable_by_id(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)
    chunk = _chunk("chunk-1", "doc-1", ["AllEmployees"], [0.1, 0.2, 0.3], text="hello world")

    await service.index([chunk])

    stored = service._collection.get(ids=["chunk-1"])
    assert stored["ids"] == ["chunk-1"]
    assert stored["documents"] == ["hello world"]
    metadatas = stored["metadatas"]
    assert metadatas is not None
    assert metadatas[0]["document_id"] == "doc-1"
    assert metadatas[0]["acl_tags"] == "AllEmployees"


async def test_search_applies_any_tag_overlap_acl_filter(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)
    finance_chunk = _chunk(
        "finance-1", "doc-f", ["Finance"], [1.0, 0.0, 0.0], text="finance content"
    )
    hr_chunk = _chunk("hr-1", "doc-h", ["HR"], [1.0, 0.0, 0.0], text="hr content")
    await service.index([finance_chunk, hr_chunk])

    finance_user_results = await service.search(
        query_embedding=[1.0, 0.0, 0.0],
        acl_filter=SecurityFilter(any_of_tags=["Finance", "AllEmployees"]),
        top_k=5,
    )
    hr_user_results = await service.search(
        query_embedding=[1.0, 0.0, 0.0],
        acl_filter=SecurityFilter(any_of_tags=["HR"]),
        top_k=5,
    )
    no_access_results = await service.search(
        query_embedding=[1.0, 0.0, 0.0],
        acl_filter=SecurityFilter(any_of_tags=["Legal"]),
        top_k=5,
    )

    assert [r.chunk_id for r in finance_user_results] == ["finance-1"]
    assert [r.chunk_id for r in hr_user_results] == ["hr-1"]
    assert no_access_results == []


async def test_search_respects_top_k_after_filtering(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)
    chunks = [
        _chunk(f"chunk-{i}", f"doc-{i}", ["AllEmployees"], [1.0, 0.0, 0.0]) for i in range(5)
    ]
    await service.index(chunks)

    results = await service.search(
        query_embedding=[1.0, 0.0, 0.0],
        acl_filter=SecurityFilter(any_of_tags=["AllEmployees"]),
        top_k=2,
    )

    assert len(results) == 2


async def test_delete_by_document_removes_only_its_own_chunks(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)
    await service.index(
        [
            _chunk("c1", "doc-1", ["X"], [1.0, 0.0]),
            _chunk("c2", "doc-1", ["X"], [1.0, 0.0]),
            _chunk("c3", "doc-2", ["X"], [1.0, 0.0]),
        ]
    )

    await service.delete_by_document("doc-1")

    remaining = service._collection.get()
    assert set(remaining["ids"]) == {"c3"}


async def test_search_on_empty_collection_returns_no_results(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)

    results = await service.search(
        query_embedding=[1.0, 0.0], acl_filter=SecurityFilter(any_of_tags=["X"]), top_k=5
    )

    assert results == []


async def test_index_wraps_a_chroma_failure_in_vector_search_error(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("chroma upsert exploded")

    service._collection.upsert = _boom  # type: ignore[method-assign]
    chunk = _chunk("chunk-1", "doc-1", ["AllEmployees"], [0.1, 0.2, 0.3])

    with pytest.raises(VectorSearchError, match="chroma upsert exploded"):
        await service.index([chunk])


async def test_search_wraps_a_chroma_failure_in_vector_search_error(tmp_path: Path) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)
    await service.index([_chunk("chunk-1", "doc-1", ["AllEmployees"], [0.1, 0.2, 0.3])])

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("chroma query exploded")

    service._collection.query = _boom  # type: ignore[method-assign,assignment]

    with pytest.raises(VectorSearchError, match="chroma query exploded"):
        await service.search(
            query_embedding=[0.1, 0.2, 0.3],
            acl_filter=SecurityFilter(any_of_tags=["AllEmployees"]),
            top_k=5,
        )


async def test_delete_by_document_wraps_a_chroma_failure_in_vector_search_error(
    tmp_path: Path,
) -> None:
    service = ChromaVectorSearchService(persist_dir=tmp_path)

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("chroma delete exploded")

    service._collection.delete = _boom  # type: ignore[method-assign,assignment]

    with pytest.raises(VectorSearchError, match="chroma delete exploded"):
        await service.delete_by_document("doc-1")
