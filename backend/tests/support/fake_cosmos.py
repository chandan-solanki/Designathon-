"""Minimal, purpose-built fake of azure.cosmos.aio's CosmosClient/
DatabaseProxy/ContainerProxy surface — just enough SQL-like WHERE/ORDER
BY/OFFSET-LIMIT interpretation to run the exact, finite set of queries the
three Cosmos*Repository classes issue (see their source), not a general
SQL engine.

Storage is genuinely partition-key-scoped (an item is only found by
read_item() under the exact (id, partition key) pair it was written
with, and query_items() only searches within a given partition_key when
one is passed) — real Cosmos DB behavior this fake exists specifically to
preserve, so a test can catch a regression like a lookup accidentally
scoped to the wrong partition silently "not finding" an item that
actually exists under a different one (see
CosmosChatHistoryRepository.ensure_session()'s docstring for exactly this
concern).
"""

import re
from collections.abc import AsyncIterator
from typing import Any

from azure.cosmos.exceptions import CosmosResourceNotFoundError

_WHERE_RE = re.compile(r"WHERE c\.(\w+) = @(\w+)")
_ORDER_BY_RE = re.compile(r"ORDER BY c\.(\w+) DESC")
_LIMIT_RE = re.compile(r"LIMIT @(\w+)")
_OFFSET_RE = re.compile(r"OFFSET @(\w+)")
# Cosmos returns SELECT VALUE aggregates as bare scalars, not wrapped
# documents — modelled here so a repository that unwraps them wrongly fails in
# tests rather than only against the live service.
_COUNT_RE = re.compile(r"SELECT\s+VALUE\s+COUNT\(1\)", re.IGNORECASE)


def _not_found(item: str) -> CosmosResourceNotFoundError:
    # azure-cosmos's exception __init__ isn't typed (a stub gap, not a
    # real type error) — isolated to this one constructor so the ignore
    # lives in exactly one place instead of at every raise site.
    return CosmosResourceNotFoundError(  # type: ignore[no-untyped-call]
        status_code=404, message=f"{item!r} not found"
    )


class FakeCosmosContainer:
    def __init__(self, partition_key_path: str) -> None:
        self._partition_key_field = partition_key_path.lstrip("/")
        self.items: dict[tuple[str, object], dict[str, Any]] = {}

    async def upsert_item(self, body: dict[str, Any]) -> dict[str, Any]:
        key = (str(body["id"]), body[self._partition_key_field])
        self.items[key] = dict(body)
        return dict(body)

    async def read_item(self, item: str, partition_key: object) -> dict[str, Any]:
        key = (item, partition_key)
        if key not in self.items:
            raise _not_found(item)
        return dict(self.items[key])

    async def delete_item(self, item: str, partition_key: object) -> None:
        key = (item, partition_key)
        if key not in self.items:
            raise _not_found(item)
        del self.items[key]

    # AsyncIterator[Any], not [dict], because a SELECT VALUE aggregate yields a
    # scalar — the same widening the real client's results have.
    def query_items(
        self,
        query: str,
        parameters: list[dict[str, Any]] | None = None,
        partition_key: object | None = None,
    ) -> AsyncIterator[Any]:
        params = {parameter["name"]: parameter["value"] for parameter in (parameters or [])}
        rows = [
            item
            for (_, item_partition_key), item in self.items.items()
            if partition_key is None or item_partition_key == partition_key
        ]

        where_match = _WHERE_RE.search(query)
        if where_match:
            field, param_name = where_match.groups()
            expected = params[f"@{param_name}"]
            rows = [row for row in rows if row.get(field) == expected]

        if _COUNT_RE.search(query):
            # Aggregates ignore ORDER BY/OFFSET/LIMIT and collapse to one row.
            return _aiter([len(rows)])

        order_match = _ORDER_BY_RE.search(query)
        if order_match:
            (field,) = order_match.groups()
            rows = sorted(rows, key=lambda row: row[field], reverse=True)

        # OFFSET before LIMIT, matching Cosmos: OFFSET skips rows of the
        # already-ordered set, then LIMIT takes from what remains.
        offset_match = _OFFSET_RE.search(query)
        if offset_match:
            (param_name,) = offset_match.groups()
            rows = rows[params[f"@{param_name}"] :]

        limit_match = _LIMIT_RE.search(query)
        if limit_match:
            (param_name,) = limit_match.groups()
            rows = rows[: params[f"@{param_name}"]]

        return _aiter(rows)


async def _aiter(rows: list[Any]) -> AsyncIterator[Any]:
    for row in rows:
        yield row


class FakeDatabaseProxy:
    def __init__(self) -> None:
        self.containers: dict[str, FakeCosmosContainer] = {}
        self.create_container_calls = 0

    async def create_container_if_not_exists(
        self, id: str, partition_key: Any
    ) -> FakeCosmosContainer:
        self.create_container_calls += 1
        if id not in self.containers:
            self.containers[id] = FakeCosmosContainer(partition_key.path)
        return self.containers[id]


class FakeCosmosClient:
    def __init__(self) -> None:
        self.database = FakeDatabaseProxy()
        self.create_database_calls = 0

    async def create_database_if_not_exists(self, id: str) -> FakeDatabaseProxy:
        self.create_database_calls += 1
        return self.database
