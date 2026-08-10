from datetime import UTC, datetime, timedelta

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


async def _seed(container: ProviderContainer, count: int, user_id: str = "alice") -> None:
    for i in range(count):
        await container.audit_log.append(
            AuditEntry(
                id=f"{user_id}-{i}",
                user_id=user_id,
                action="document.upload",
                timestamp=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=i),
            )
        )


async def test_audit_log_offset_pages_through_entries(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _seed(test_container, 5)

    first = await async_client.get("/api/v1/admin/audit-log", params={"limit": 2, "offset": 0})
    second = await async_client.get("/api/v1/admin/audit-log", params={"limit": 2, "offset": 2})

    assert [e["id"] for e in first.json()] == ["alice-4", "alice-3"]
    assert [e["id"] for e in second.json()] == ["alice-2", "alice-1"]


async def test_audit_log_reports_unpaginated_total_in_a_header(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _seed(test_container, 5)

    response = await async_client.get("/api/v1/admin/audit-log", params={"limit": 2})

    assert len(response.json()) == 2
    # The header must describe the whole result set, not the page.
    assert response.headers["X-Total-Count"] == "5"


async def test_audit_log_total_reflects_the_user_filter(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _seed(test_container, 3, user_id="alice")
    await _seed(test_container, 2, user_id="bob")

    response = await async_client.get("/api/v1/admin/audit-log", params={"user_id": "bob"})

    assert response.headers["X-Total-Count"] == "2"


async def test_audit_log_offset_past_the_end_is_empty_but_still_reports_total(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _seed(test_container, 3)

    response = await async_client.get("/api/v1/admin/audit-log", params={"offset": 99})

    assert response.status_code == 200
    assert response.json() == []
    assert response.headers["X-Total-Count"] == "3"


async def test_audit_log_rejects_a_negative_offset(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/admin/audit-log", params={"offset": -1})

    assert response.status_code == 422
