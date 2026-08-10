from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.interfaces.audit_log_repository import AuditLogRepository
from app.domain.models.chat import AuditEntry
from app.providers.local._sqlite_datetime import to_aware_utc, to_naive_utc
from app.providers.local.sqlite_models import AuditLogORM


class SqliteAuditLogRepository(AuditLogRepository):
    """SQLite-backed AuditLogRepository (see roadmap §6). Azure:
    CosmosAuditLogRepository (Sprint 19)."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def append(self, entry: AuditEntry) -> None:
        async with self._sessionmaker() as session, session.begin():
            session.add(_to_orm(entry))

    async def list(
        self, user_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[AuditEntry]:
        async with self._sessionmaker() as session:
            stmt = select(AuditLogORM).order_by(AuditLogORM.timestamp.desc())
            if user_id is not None:
                stmt = stmt.where(AuditLogORM.user_id == user_id)
            # Applied after the filter so OFFSET counts matching rows, not all
            # rows — SQLAlchemy builds the statement lazily, but the ordering
            # of these calls is what the emitted SQL means.
            stmt = stmt.limit(limit).offset(offset)
            rows = (await session.execute(stmt)).scalars().all()
        return [_to_domain(row) for row in rows]

    async def count(self, user_id: str | None = None) -> int:
        async with self._sessionmaker() as session:
            stmt = select(func.count()).select_from(AuditLogORM)
            if user_id is not None:
                stmt = stmt.where(AuditLogORM.user_id == user_id)
            return (await session.execute(stmt)).scalar_one()


def _to_orm(entry: AuditEntry) -> AuditLogORM:
    return AuditLogORM(
        id=entry.id,
        user_id=entry.user_id,
        action=entry.action,
        timestamp=to_naive_utc(entry.timestamp),
        resource_id=entry.resource_id,
        detail=entry.detail,
        query=entry.query,
        rewritten_query=entry.rewritten_query,
        retrieved_chunk_ids=list(entry.retrieved_chunk_ids),
        answer_snippet=entry.answer_snippet,
        latency_ms=entry.latency_ms,
    )


def _to_domain(orm: AuditLogORM) -> AuditEntry:
    return AuditEntry(
        id=orm.id,
        user_id=orm.user_id,
        action=orm.action,
        timestamp=to_aware_utc(orm.timestamp),
        resource_id=orm.resource_id,
        detail=orm.detail,
        query=orm.query,
        rewritten_query=orm.rewritten_query,
        retrieved_chunk_ids=list(orm.retrieved_chunk_ids),
        answer_snippet=orm.answer_snippet,
        latency_ms=orm.latency_ms,
    )
