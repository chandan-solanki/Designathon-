from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.models.chat import ChatMessage, MessageRole
from app.domain.models.citation import Citation
from app.providers.local.sqlite_chat_history_repository import SqliteChatHistoryRepository
from app.providers.local.sqlite_models import (
    ChatSessionORM,
    build_engine,
    build_sessionmaker,
    create_all,
)


async def _repo(
    tmp_path: Path,
) -> tuple[SqliteChatHistoryRepository, async_sessionmaker[AsyncSession]]:
    engine = build_engine(str(tmp_path / "app.db"))
    await create_all(engine)
    sessionmaker = build_sessionmaker(engine)
    return SqliteChatHistoryRepository(sessionmaker), sessionmaker


def _message(**overrides: object) -> ChatMessage:
    defaults: dict[str, object] = {
        "id": "msg-1",
        "session_id": "session-1",
        "role": MessageRole.USER,
        "content": "hello",
        "citations": [],
        "created_at": datetime.now(UTC),
    }
    defaults.update(overrides)
    return ChatMessage(**defaults)  # type: ignore[arg-type]


async def test_save_and_get_recent_round_trips_messages(tmp_path: Path) -> None:
    repo, _ = await _repo(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    await repo.save(_message(id="msg-1", content="first", created_at=base))
    await repo.save(_message(id="msg-2", content="second", created_at=base + timedelta(seconds=1)))

    recent = await repo.get_recent("session-1", limit=10)

    assert [m.content for m in recent] == ["first", "second"]
    assert recent[0].created_at.tzinfo is not None


async def test_get_recent_respects_limit_and_returns_chronological_order(tmp_path: Path) -> None:
    repo, _ = await _repo(tmp_path)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(5):
        created_at = base + timedelta(seconds=i)
        await repo.save(_message(id=f"msg-{i}", content=str(i), created_at=created_at))

    recent = await repo.get_recent("session-1", limit=2)

    assert [m.content for m in recent] == ["3", "4"]


async def test_get_recent_only_returns_messages_for_the_given_session(tmp_path: Path) -> None:
    repo, _ = await _repo(tmp_path)
    await repo.save(_message(id="msg-1", session_id="session-1", content="a"))
    await repo.save(_message(id="msg-2", session_id="session-2", content="b"))

    recent = await repo.get_recent("session-1", limit=10)

    assert [m.content for m in recent] == ["a"]


async def test_save_and_get_recent_round_trips_citations(tmp_path: Path) -> None:
    repo, _ = await _repo(tmp_path)
    citation = Citation(number=1, document_id="doc-1", document_name="policy.pdf", page=2)
    await repo.save(_message(citations=[citation]))

    [message] = await repo.get_recent("session-1", limit=10)

    assert message.citations == [citation]


async def test_list_sessions_returns_only_the_given_users_sessions_most_recent_first(
    tmp_path: Path,
) -> None:
    repo, sessionmaker = await _repo(tmp_path)
    async with sessionmaker() as session, session.begin():
        session.add_all(
            [
                ChatSessionORM(
                    id="s1",
                    user_id="alice",
                    title="first",
                    created_at=datetime(2026, 1, 1),
                    updated_at=datetime(2026, 1, 1),
                ),
                ChatSessionORM(
                    id="s2",
                    user_id="alice",
                    title="second",
                    created_at=datetime(2026, 1, 2),
                    updated_at=datetime(2026, 1, 3),
                ),
                ChatSessionORM(
                    id="s3",
                    user_id="bob",
                    title="other",
                    created_at=datetime(2026, 1, 1),
                    updated_at=datetime(2026, 1, 1),
                ),
            ]
        )

    sessions = await repo.list_sessions("alice")

    assert [s.id for s in sessions] == ["s2", "s1"]
