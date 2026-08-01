"""SQLAlchemy ORM models backing the SQLite repositories (see roadmap §6).

These are physical-storage shapes only — `domain/models/` stays the single
source of truth for the app's logical schema. Each `Sqlite*Repository`
translates between the two.
"""

from datetime import datetime
from pathlib import Path

from sqlalchemy import JSON, ForeignKey, String, Text, create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

_MEMORY_DB_PATH = ":memory:"


class Base(DeclarativeBase):
    pass


class DocumentORM(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    content_type: Mapped[str] = mapped_column(String, nullable=False)
    storage_uri: Mapped[str] = mapped_column(String, nullable=False)
    acl_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    uploaded_by: Mapped[str] = mapped_column(String, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class ChatSessionORM(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)


class ChatMessageORM(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String, ForeignKey("chat_sessions.id"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(nullable=False, index=True)


class AuditLogORM(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(nullable=False, index=True)
    resource_id: Mapped[str | None] = mapped_column(String, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    query: Mapped[str | None] = mapped_column(Text, nullable=True)
    rewritten_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    answer_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(nullable=True)


def build_engine(db_path: str) -> AsyncEngine:
    """`:memory:` gets a `StaticPool` so every session shares the same
    in-memory connection (see roadmap §6 testing strategy — otherwise each
    checkout would open a fresh, empty in-memory database). Real file paths
    use the default pool and have their parent directory created."""
    if db_path == _MEMORY_DB_PATH:
        return create_async_engine(
            f"sqlite+aiosqlite:///{_MEMORY_DB_PATH}",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return create_async_engine(f"sqlite+aiosqlite:///{db_path}")


def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_all(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def create_all_sync(db_path: str) -> None:
    """Synchronous schema bootstrap for real on-disk databases — no event
    loop involved at all, so it's safe to call from container.py regardless
    of whether the caller already has one running.

    This matters because uvicorn imports `app.main` (which builds the
    ProviderContainer) *from inside its own already-running event loop*
    (it defers the app import until `Server.serve()`, itself started via
    `asyncio.run()`) — unlike pytest, which imports modules during plain
    synchronous collection. An `asyncio.run()`-based bootstrap works under
    pytest but raises "cannot be called from a running event loop" under
    real `uvicorn app.main:app`, which is exactly the failure mode this
    avoids. DDL doesn't need to be async, so the plain sqlite3 driver here
    sidesteps the whole problem rather than working around it.
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()
