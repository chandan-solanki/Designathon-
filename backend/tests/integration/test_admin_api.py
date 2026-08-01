from datetime import UTC, datetime

from httpx import AsyncClient

from app.core.container import ProviderContainer
from app.domain.models.chat import AuditEntry


async def test_audit_log_starts_empty(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/admin/audit-log")

    assert response.status_code == 200
    assert response.json() == []


async def test_audit_log_lists_seeded_entries_most_recent_first(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await test_container.audit_log.append(
        AuditEntry(
            id="a1",
            user_id="alice",
            action="document.upload",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            resource_id="doc-1",
        )
    )
    await test_container.audit_log.append(
        AuditEntry(
            id="a2",
            user_id="alice",
            action="document.delete",
            timestamp=datetime(2026, 1, 2, tzinfo=UTC),
            resource_id="doc-1",
        )
    )

    response = await async_client.get("/api/v1/admin/audit-log")

    assert response.status_code == 200
    entries = response.json()
    assert [entry["id"] for entry in entries] == ["a2", "a1"]


async def test_audit_log_filters_by_user_id(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await test_container.audit_log.append(
        AuditEntry(
            id="a1", user_id="alice", action="document.upload", timestamp=datetime.now(UTC)
        )
    )
    await test_container.audit_log.append(
        AuditEntry(id="a2", user_id="bob", action="document.upload", timestamp=datetime.now(UTC))
    )

    response = await async_client.get("/api/v1/admin/audit-log", params={"user_id": "bob"})

    assert response.status_code == 200
    entries = response.json()
    assert [entry["id"] for entry in entries] == ["a2"]


async def test_audit_log_respects_limit(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    for i in range(3):
        await test_container.audit_log.append(
            AuditEntry(
                id=f"a{i}",
                user_id="alice",
                action="document.upload",
                timestamp=datetime(2026, 1, 1 + i, tzinfo=UTC),
            )
        )

    response = await async_client.get("/api/v1/admin/audit-log", params={"limit": 2})

    assert response.status_code == 200
    assert len(response.json()) == 2
