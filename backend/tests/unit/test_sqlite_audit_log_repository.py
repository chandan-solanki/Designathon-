from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.domain.models.chat import AuditEntry
from app.providers.local.sqlite_audit_log_repository import SqliteAuditLogRepository
from app.providers.local.sqlite_models import build_engine, build_sessionmaker, create_all


async def _repo(tmp_path: Path) -> SqliteAuditLogRepository:
    engine = build_engine(str(tmp_path / "app.db"))
    await create_all(engine)
    return SqliteAuditLogRepository(build_sessionmaker(engine))


def _entry(**overrides: object) -> AuditEntry:
    defaults: dict[str, object] = {
        "id": "audit-1",
        "user_id": "alice",
        "action": "document.upload",
        "timestamp": datetime.now(UTC),
        "resource_id": "doc-1",
        "detail": "filename=policy.pdf status=indexed",
    }
    defaults.update(overrides)
    return AuditEntry(**defaults)  # type: ignore[arg-type]


async def test_append_and_list_round_trips_entry(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    entry = _entry()

    await repo.append(entry)
    entries = await repo.list()

    assert len(entries) == 1
    assert entries[0].id == entry.id
    assert entries[0].action == "document.upload"
    assert entries[0].resource_id == "doc-1"
    assert entries[0].detail == entry.detail
    assert entries[0].timestamp.tzinfo is not None


async def test_list_filters_by_user_id(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    await repo.append(_entry(id="a1", user_id="alice"))
    await repo.append(_entry(id="a2", user_id="bob"))

    entries = await repo.list(user_id="bob")

    assert [e.id for e in entries] == ["a2"]


async def test_list_respects_limit_and_orders_most_recent_first(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(3):
        await repo.append(_entry(id=f"a{i}", timestamp=base + timedelta(seconds=i)))

    entries = await repo.list(limit=2)

    assert [e.id for e in entries] == ["a2", "a1"]


async def test_list_offset_walks_pages_without_repeating_or_skipping(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(5):
        await repo.append(_entry(id=f"a{i}", timestamp=base + timedelta(seconds=i)))

    first = await repo.list(limit=2, offset=0)
    second = await repo.list(limit=2, offset=2)
    third = await repo.list(limit=2, offset=4)

    # Newest first, so a4 leads and the pages tile the whole set exactly once.
    assert [e.id for e in first] == ["a4", "a3"]
    assert [e.id for e in second] == ["a2", "a1"]
    assert [e.id for e in third] == ["a0"]


async def test_list_offset_past_the_end_returns_empty(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    await repo.append(_entry(id="a0"))

    assert await repo.list(limit=10, offset=50) == []


async def test_list_offset_counts_only_rows_matching_the_user_filter(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    # Interleaved so an OFFSET applied before the WHERE would skip bob's rows.
    for i in range(4):
        await repo.append(
            _entry(id=f"alice{i}", user_id="alice", timestamp=base + timedelta(seconds=i * 2))
        )
        await repo.append(
            _entry(id=f"bob{i}", user_id="bob", timestamp=base + timedelta(seconds=i * 2 + 1))
        )

    entries = await repo.list(user_id="bob", limit=2, offset=1)

    assert [e.id for e in entries] == ["bob2", "bob1"]


async def test_count_ignores_limit_and_offset(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    for i in range(7):
        await repo.append(_entry(id=f"a{i}"))

    assert await repo.count() == 7


async def test_count_respects_the_user_filter(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)
    await repo.append(_entry(id="a1", user_id="alice"))
    await repo.append(_entry(id="a2", user_id="bob"))
    await repo.append(_entry(id="a3", user_id="bob"))

    assert await repo.count(user_id="bob") == 2
    assert await repo.count(user_id="nobody") == 0


async def test_count_of_empty_log_is_zero(tmp_path: Path) -> None:
    repo = await _repo(tmp_path)

    assert await repo.count() == 0
