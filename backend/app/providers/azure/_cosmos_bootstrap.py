"""Shared, idempotent Cosmos DB database+container bootstrap for the three
Cosmos*Repository classes (roadmap Sprint 15 §6) — mirrors
AzureBlobStorageService._ensure_container / AzureAISearchService._ensure_index's
lazy-on-first-use pattern, so PROVIDER_METADATA_DB=cosmos works out of the
box against a freshly provisioned, empty Cosmos account, the same "just
works" bar sqlite_models.create_all_sync already clears locally.
"""

import asyncio

from azure.cosmos import PartitionKey
from azure.cosmos.aio import ContainerProxy, CosmosClient


class LazyCosmosContainer:
    """Resolves to the same ContainerProxy on every call after the first;
    creates the database and/or container if either doesn't exist yet."""

    def __init__(
        self,
        client: CosmosClient,
        database_name: str,
        container_name: str,
        partition_key_path: str,
    ) -> None:
        self._client = client
        self._database_name = database_name
        self._container_name = container_name
        self._partition_key_path = partition_key_path
        self._container: ContainerProxy | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> ContainerProxy:
        if self._container is not None:
            return self._container
        async with self._lock:
            if self._container is None:
                database = await self._client.create_database_if_not_exists(
                    id=self._database_name
                )
                self._container = await database.create_container_if_not_exists(
                    id=self._container_name,
                    partition_key=PartitionKey(path=self._partition_key_path),
                )
        return self._container
