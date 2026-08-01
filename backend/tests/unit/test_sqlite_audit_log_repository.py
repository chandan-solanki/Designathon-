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
