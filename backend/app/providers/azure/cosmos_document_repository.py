from datetime import UTC, datetime
from typing import Any

from azure.cosmos.aio import CosmosClient
from azure.cosmos.exceptions import CosmosResourceNotFoundError

from app.domain.exceptions import DocumentNotFoundError
from app.domain.interfaces.document_metadata_repository import DocumentMetadataRepository
from app.domain.models.document import Document, DocumentStatus
from app.providers.azure._cosmos_bootstrap import LazyCosmosContainer
from app.providers.azure._cosmos_datetime import from_iso, to_iso

_CONTAINER_NAME = "documents"
_PARTITION_KEY_PATH = "/id"


class CosmosDocumentRepository(DocumentMetadataRepository):
    """Azure Cosmos DB-backed DocumentMetadataRepository (roadmap Sprint 15
    §6) — the Azure counterpart to SqliteDocumentMetadataRepository: same
    get()/update_status() "raise DocumentNotFoundError for an unknown id"
    contract, and — matching that sibling's own behavior — no wrapping of
    any other Cosmos failure (a throttled/unavailable request propagates
    raw and becomes a generic 500; this repository layer was never given
    its own ProviderError category, on either the SQLite or Cosmos side).

    Partition key: /id — documents are only ever looked up/updated by id,
    never listed by some other shared key, so each document gets its own
    partition, the same access pattern a primary-key-only SQLite table has.
    """

    def __init__(self, client: CosmosClient, database_name: str) -> None:
        self._container = LazyCosmosContainer(
            client, database_name, _CONTAINER_NAME, _PARTITION_KEY_PATH
        )

    async def save(self, document: Document) -> None:
        container = await self._container.get()
        await container.upsert_item(_to_item(document))

    async def get(self, document_id: str) -> Document:
        container = await self._container.get()
        try:
            item = await container.read_item(item=document_id, partition_key=document_id)
        except CosmosResourceNotFoundError as exc:
            raise DocumentNotFoundError(document_id) from exc
        return _to_domain(item)

    async def list(self, acl_tags: list[str] | None = None) -> list[Document]:
        container = await self._container.get()
        documents = [
            _to_domain(item) async for item in container.query_items(query="SELECT * FROM c")
        ]
        if acl_tags is None:
            return documents
        allowed = set(acl_tags)
        return [document for document in documents if allowed & set(document.acl_tags)]

    async def update_status(
        self, document_id: str, status: DocumentStatus, error_message: str | None = None
    ) -> None:
        container = await self._container.get()
        try:
            item = await container.read_item(item=document_id, partition_key=document_id)
        except CosmosResourceNotFoundError as exc:
            raise DocumentNotFoundError(document_id) from exc
        item["status"] = status.value
        item["error_message"] = error_message
        item["updated_at"] = to_iso(datetime.now(UTC))
        await container.upsert_item(item)

    async def delete(self, document_id: str) -> None:
        container = await self._container.get()
        try:
            await container.delete_item(item=document_id, partition_key=document_id)
        except CosmosResourceNotFoundError:
            return  # matches SqliteDocumentMetadataRepository.delete()'s no-op-if-missing


def _to_item(document: Document) -> dict[str, Any]:
    return {
        "id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "storage_uri": document.storage_uri,
        "acl_tags": list(document.acl_tags),
        "status": document.status.value,
        "uploaded_by": document.uploaded_by,
        "uploaded_at": to_iso(document.uploaded_at),
        "updated_at": to_iso(document.updated_at),
        "error_message": document.error_message,
    }


def _to_domain(item: dict[str, Any]) -> Document:
    return Document(
        id=str(item["id"]),
        filename=str(item["filename"]),
        content_type=str(item["content_type"]),
        storage_uri=str(item["storage_uri"]),
        acl_tags=list(item["acl_tags"]),
        status=DocumentStatus(item["status"]),
        uploaded_by=str(item["uploaded_by"]),
        uploaded_at=from_iso(str(item["uploaded_at"])),
        updated_at=from_iso(str(item["updated_at"])),
        error_message=item.get("error_message"),
    )
