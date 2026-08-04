from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.models.chat import ChatMessage, ChatSession, MessageRole
from app.domain.models.citation import Citation
from app.providers.local._sqlite_datetime import to_aware_utc, to_naive_utc
from app.providers.local.sqlite_models import ChatMessageORM, ChatSessionORM


class SqliteChatHistoryRepository(ChatHistoryRepository):
    """SQLite-backed ChatHistoryRepository (see roadmap §6, §16). Azure:
    CosmosChatHistoryRepository (Sprint 19)."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def get_recent(self, session_id: str, limit: int) -> list[ChatMessage]:
        async with self._sessionmaker() as session:
            stmt = (
                select(ChatMessageORM)
                .where(ChatMessageORM.session_id == session_id)
                .order_by(ChatMessageORM.created_at.desc())
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
        return [_message_to_domain(row) for row in reversed(rows)]

    async def save(self, message: ChatMessage) -> None:
        async with self._sessionmaker() as session, session.begin():
            session.add(_message_to_orm(message))

    async def list_sessions(self, user_id: str) -> list[ChatSession]:
        async with self._sessionmaker() as session:
            stmt = (
                select(ChatSessionORM)
                .where(ChatSessionORM.user_id == user_id)
                .order_by(ChatSessionORM.updated_at.desc())
            )
            rows = (await session.execute(stmt)).scalars().all()
        return [_session_to_domain(row) for row in rows]

    async def ensure_session(
        self, session_id: str, user_id: str, title: str | None = None
    ) -> None:
        now = to_naive_utc(datetime.now(UTC))
        async with self._sessionmaker() as session, session.begin():
            existing = await session.get(ChatSessionORM, session_id)
            if existing is None:
                session.add(
                    ChatSessionORM(
                        id=session_id,
                        user_id=user_id,
                        title=title,
                        created_at=now,
                        updated_at=now,
                    )
                )
            else:
                existing.updated_at = now


def _message_to_orm(message: ChatMessage) -> ChatMessageORM:
    return ChatMessageORM(
        id=message.id,
        session_id=message.session_id,
        role=message.role.value,
        content=message.content,
        citations=[citation.model_dump() for citation in message.citations],
        created_at=to_naive_utc(message.created_at),
    )


def _message_to_domain(orm: ChatMessageORM) -> ChatMessage:
    return ChatMessage(
        id=orm.id,
        session_id=orm.session_id,
        role=MessageRole(orm.role),
        content=orm.content,
        citations=[Citation.model_validate(citation) for citation in orm.citations],
        created_at=to_aware_utc(orm.created_at),
    )


def _session_to_domain(orm: ChatSessionORM) -> ChatSession:
    return ChatSession(
        id=orm.id,
        user_id=orm.user_id,
        title=orm.title,
        created_at=to_aware_utc(orm.created_at),
        updated_at=to_aware_utc(orm.updated_at),
    )
