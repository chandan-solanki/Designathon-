from datetime import UTC, datetime

from app.domain.models.chat import AuditEntry
from app.providers.azure.cosmos_audit_repository import CosmosAuditLogRepository
from tests.support.fake_cosmos import FakeCosmosClient


def _repo(client: FakeCosmosClient | None = None) -> CosmosAuditLogRepository:
    return CosmosAuditLogRepository(client or FakeCosmosClient(), "ragdb")  # type: ignore[arg-type]


def _entry(**overrides: object) -> AuditEntry:
    defaults: dict[str, object] = {
        "id": "entry-1",
        "user_id": "alice",
        "action": "chat.query",
        "timestamp": datetime.now(UTC),
    }
    defaults.update(overrides)
    return AuditEntry(**defaults)  # type: ignore[arg-type]


async def test_append_and_list_round_trips_entry() -> None:
    repo = _repo()
    entry = _entry(
        detail="answer_length=42",
        query="What is the remote work policy?",
        rewritten_query="What does the remote work policy say?",
        retrieved_chunk_ids=["chunk-1", "chunk-2"],
        answer_snippet="Remote work is allowed...",
        latency_ms=123.4,
    )

    await repo.append(entry)
    [fetched] = await repo.list()

    assert fetched.id == entry.id
    assert fetched.action == "chat.query"
    assert fetched.detail == "answer_length=42"
    assert fetched.retrieved_chunk_ids == ["chunk-1", "chunk-2"]
    assert fetched.latency_ms == 123.4
    assert fetched.timestamp.tzinfo is not None


async def test_list_filters_by_user_id() -> None:
    repo = _repo()
    await repo.append(_entry(id="entry-1", user_id="alice"))
    await repo.append(_entry(id="entry-2", user_id="bob"))

    entries = await repo.list(user_id="alice")

    assert [entry.id for entry in entries] == ["entry-1"]


async def test_list_without_user_id_returns_every_user() -> None:
    """Cross-partition fan-out — see this repository's class docstring."""
    repo = _repo()
    await repo.append(_entry(id="entry-1", user_id="alice"))
    await repo.append(_entry(id="entry-2", user_id="bob"))

    entries = await repo.list()

    assert {entry.id for entry in entries} == {"entry-1", "entry-2"}


async def test_list_orders_most_recent_first() -> None:
    repo = _repo()
    await repo.append(_entry(id="entry-1", timestamp=datetime(2026, 1, 1, tzinfo=UTC)))
    await repo.append(_entry(id="entry-2", timestamp=datetime(2026, 1, 3, tzinfo=UTC)))
    await repo.append(_entry(id="entry-3", timestamp=datetime(2026, 1, 2, tzinfo=UTC)))

    entries = await repo.list()

    assert [entry.id for entry in entries] == ["entry-2", "entry-3", "entry-1"]


async def test_list_respects_limit() -> None:
    repo = _repo()
    for day in range(1, 6):
        await repo.append(_entry(id=f"entry-{day}", timestamp=datetime(2026, 1, day, tzinfo=UTC)))

    entries = await repo.list(limit=2)

    assert len(entries) == 2


async def test_list_respects_limit_when_scoped_to_a_user() -> None:
    repo = _repo()
    for day in range(1, 6):
        await repo.append(
            _entry(id=f"entry-{day}", user_id="alice", timestamp=datetime(2026, 1, day, tzinfo=UTC))
        )

    entries = await repo.list(user_id="alice", limit=2)

    assert len(entries) == 2


async def test_container_is_bootstrapped_only_once_across_calls() -> None:
    client = FakeCosmosClient()
    repo = _repo(client)

    await repo.append(_entry())
    await repo.list()
    await repo.list(user_id="alice")

    assert client.create_database_calls == 1
    assert client.database.create_container_calls == 1


async def test_list_offset_walks_pages_without_repeating_or_skipping() -> None:
    repo = _repo()
    for day in range(1, 6):
        await repo.append(_entry(id=f"entry-{day}", timestamp=datetime(2026, 1, day, tzinfo=UTC)))

    first = await repo.list(limit=2, offset=0)
    second = await repo.list(limit=2, offset=2)
    third = await repo.list(limit=2, offset=4)

    assert [e.id for e in first] == ["entry-5", "entry-4"]
    assert [e.id for e in second] == ["entry-3", "entry-2"]
    assert [e.id for e in third] == ["entry-1"]


async def test_list_offset_past_the_end_returns_empty() -> None:
    repo = _repo()
    await repo.append(_entry())

    assert await repo.list(limit=10, offset=50) == []


async def test_list_offset_applies_within_a_user_partition() -> None:
    repo = _repo()
    for day in range(1, 4):
        await repo.append(
            _entry(id=f"alice-{day}", user_id="alice", timestamp=datetime(2026, 1, day, tzinfo=UTC))
        )
    await repo.append(_entry(id="bob-1", user_id="bob"))

    entries = await repo.list(user_id="alice", limit=2, offset=1)

    assert [e.id for e in entries] == ["alice-2", "alice-1"]


async def test_count_returns_the_scalar_aggregate() -> None:
    repo = _repo()
    for day in range(1, 5):
        await repo.append(_entry(id=f"entry-{day}", timestamp=datetime(2026, 1, day, tzinfo=UTC)))

    assert await repo.count() == 4


async def test_count_respects_the_user_filter() -> None:
    repo = _repo()
    await repo.append(_entry(id="entry-1", user_id="alice"))
    await repo.append(_entry(id="entry-2", user_id="bob"))
    await repo.append(_entry(id="entry-3", user_id="bob"))

    assert await repo.count(user_id="bob") == 2


async def test_count_of_empty_container_is_zero() -> None:
    repo = _repo()

    assert await repo.count() == 0
