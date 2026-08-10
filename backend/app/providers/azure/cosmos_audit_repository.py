from typing import Any

from azure.cosmos.aio import CosmosClient

from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.models.chat import AuditEntry
from app.providers.azure._cosmos_bootstrap import LazyCosmosContainer
from app.providers.azure._cosmos_datetime import from_iso, to_iso

_CONTAINER_NAME = "audit_log"
_PARTITION_KEY_PATH = "/user_id"


class CosmosAuditLogRepository(AuditLogRepository):
    """Azure Cosmos DB-backed AuditLogRepository (roadmap Sprint 15 §6) —
    the Azure counterpart to SqliteAuditLogRepository.

    Partition key: /user_id — append() always writes into the entry's own
    partition, and list(user_id=...) (the common case) is a single-
    partition query; list(user_id=None) (roadmap §14's admin "every
    user's activity" view) is a cross-partition fan-out, same tradeoff
    CosmosDocumentRepository.list() and ChatHistoryRepository's `groups`-
    less no-scope queries already accept at this hackathon scale.
    """

    def __init__(self, client: CosmosClient, database_name: str) -> None:
        self._container = LazyCosmosContainer(
            client, database_name, _CONTAINER_NAME, _PARTITION_KEY_PATH
        )

    async def append(self, entry: AuditEntry) -> None:
        container = await self._container.get()
        await container.upsert_item(_to_item(entry))

    async def list(
        self, user_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[AuditEntry]:
        container = await self._container.get()
        if user_id is not None:
            query = (
                "SELECT * FROM c WHERE c.user_id = @user_id "
                "ORDER BY c.timestamp DESC OFFSET @offset LIMIT @limit"
            )
            parameters: list[dict[str, Any]] = [
                {"name": "@user_id", "value": user_id},
                {"name": "@offset", "value": offset},
                {"name": "@limit", "value": limit},
            ]
            items = [
                item
                async for item in container.query_items(
                    query=query, parameters=parameters, partition_key=user_id
                )
            ]
        else:
            query = "SELECT * FROM c ORDER BY c.timestamp DESC OFFSET @offset LIMIT @limit"
            parameters = [
                {"name": "@offset", "value": offset},
                {"name": "@limit", "value": limit},
            ]
            items = [
                item async for item in container.query_items(query=query, parameters=parameters)
            ]
        return [_to_domain(item) for item in items]

    async def count(self, user_id: str | None = None) -> int:
        container = await self._container.get()
        # SELECT VALUE COUNT(1) yields a single scalar rather than a wrapped
        # document, so the aggregate never materializes the matching items.
        if user_id is not None:
            results = [
                item
                async for item in container.query_items(
                    query="SELECT VALUE COUNT(1) FROM c WHERE c.user_id = @user_id",
                    parameters=[{"name": "@user_id", "value": user_id}],
                    partition_key=user_id,
                )
            ]
        else:
            results = [
                item async for item in container.query_items(query="SELECT VALUE COUNT(1) FROM c")
            ]
        # query_items is typed as yielding documents, but SELECT VALUE returns
        # a bare scalar — hence the widening before int(). An empty container
        # can also return no rows at all rather than a zero.
        if not results:
            return 0
        total: Any = results[0]
        return int(total)


def _to_item(entry: AuditEntry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "user_id": entry.user_id,
        "action": entry.action,
        "timestamp": to_iso(entry.timestamp),
        "resource_id": entry.resource_id,
        "detail": entry.detail,
        "query": entry.query,
        "rewritten_query": entry.rewritten_query,
        "retrieved_chunk_ids": list(entry.retrieved_chunk_ids),
        "answer_snippet": entry.answer_snippet,
        "latency_ms": entry.latency_ms,
    }


def _to_domain(item: dict[str, Any]) -> AuditEntry:
    return AuditEntry(
        id=str(item["id"]),
        user_id=str(item["user_id"]),
        action=str(item["action"]),
        timestamp=from_iso(str(item["timestamp"])),
        resource_id=item.get("resource_id"),
        detail=item.get("detail"),
        query=item.get("query"),
        rewritten_query=item.get("rewritten_query"),
        retrieved_chunk_ids=list(item.get("retrieved_chunk_ids", [])),
        answer_snippet=item.get("answer_snippet"),
        latency_ms=item.get("latency_ms"),
    )
