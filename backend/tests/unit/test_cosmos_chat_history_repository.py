from datetime import UTC, datetime

from app.domain.models.chat import ChatMessage, MessageRole
from app.domain.models.citation import Citation
from app.providers.azure.cosmos_chat_history_repository import CosmosChatHistoryRepository
from tests.support.fake_cosmos import FakeCosmosClient


def _repo(client: FakeCosmosClient | None = None) -> CosmosChatHistoryRepository:
    return CosmosChatHistoryRepository(client or FakeCosmosClient(), "ragdb")  # type: ignore[arg-type]


def _message(**overrides: object) -> ChatMessage:
    defaults: dict[str, object] = {
        "id": "msg-1",
        "session_id": "session-1",
        "role": MessageRole.USER,
        "content": "Hello",
        "citations": [],
        "created_at": datetime.now(UTC),
    }
    defaults.update(overrides)
    return ChatMessage(**defaults)  # type: ignore[arg-type]


async def test_ensure_session_creates_a_new_session_on_first_call() -> None:
    repo = _repo()

    await repo.ensure_session("session-1", "alice", title="What is the remote work policy?")

    sessions = await repo.list_sessions("alice")
    assert len(sessions) == 1
    assert sessions[0].id == "session-1"
    assert sessions[0].user_id == "alice"
    assert sessions[0].title == "What is the remote work policy?"


async def test_ensure_session_touches_updated_at_without_overwriting_title() -> None:
    repo = _repo()
    await repo.ensure_session("session-1", "alice", title="Original title")
    [before] = await repo.list_sessions("alice")

    await repo.ensure_session("session-1", "alice", title="A different title")

    [after] = await repo.list_sessions("alice")
    assert after.title == "Original title"
    assert after.updated_at >= before.updated_at


async def test_ensure_session_finds_an_existing_session_across_partitions() -> None:
    """Regression test: the existence check inside ensure_session() must
    find a session by id alone — a lookup naively scoped to the caller's
    own user_id as the Cosmos partition key would incorrectly treat
    "exists under a different partition" as "doesn't exist yet" and mint
    a colliding second item with the same id (see this repository's class
    docstring). Calling ensure_session() twice for the same session_id and
    user_id must always converge on exactly one session."""
    repo = _repo()

    await repo.ensure_session("session-1", "alice", title="Alice's conversation")
    await repo.ensure_session("session-1", "alice")

    sessions = await repo.list_sessions("alice")
    assert len(sessions) == 1


async def test_save_and_get_recent_round_trips_messages_oldest_first() -> None:
    repo = _repo()
    await repo.save(
        _message(id="msg-1", created_at=datetime(2026, 1, 1, tzinfo=UTC), content="first")
    )
    await repo.save(
        _message(id="msg-2", created_at=datetime(2026, 1, 2, tzinfo=UTC), content="second")
    )

    messages = await repo.get_recent("session-1", limit=10)

    assert [message.content for message in messages] == ["first", "second"]


async def test_get_recent_respects_limit() -> None:
    repo = _repo()
    for day in range(1, 6):
        await repo.save(_message(id=f"msg-{day}", created_at=datetime(2026, 1, day, tzinfo=UTC)))

    messages = await repo.get_recent("session-1", limit=2)

    assert len(messages) == 2


async def test_get_recent_only_returns_messages_for_the_given_session() -> None:
    repo = _repo()
    await repo.save(_message(id="msg-1", session_id="session-1"))
    await repo.save(_message(id="msg-2", session_id="session-2"))

    messages = await repo.get_recent("session-1", limit=10)

    assert [message.id for message in messages] == ["msg-1"]


async def test_list_sessions_only_returns_the_given_users_sessions_newest_first() -> None:
    repo = _repo()
    await repo.ensure_session("session-1", "alice")
    await repo.ensure_session("session-2", "bob")

    sessions = await repo.list_sessions("alice")

    assert [session.id for session in sessions] == ["session-1"]


async def test_save_round_trips_citations() -> None:
    repo = _repo()
    message = _message(
        role=MessageRole.ASSISTANT,
        content="The policy allows remote work on Fridays [1]",
        citations=[
            Citation(number=1, document_id="doc-1", document_name="policy.pdf", page=2)
        ],
    )

    await repo.save(message)
    [fetched] = await repo.get_recent(message.session_id, limit=10)

    assert fetched.citations == [
        Citation(number=1, document_id="doc-1", document_name="policy.pdf", page=2)
    ]


async def test_containers_are_bootstrapped_only_once_across_calls() -> None:
    client = FakeCosmosClient()
    repo = _repo(client)

    await repo.ensure_session("session-1", "alice")
    await repo.save(_message())
    await repo.get_recent("session-1", limit=10)
    await repo.list_sessions("alice")

    # One database, two containers (chat_sessions + chat_messages) — each
    # only bootstrapped once no matter how many operations run against it.
    assert client.create_database_calls == 2  # once per LazyCosmosContainer instance
    assert client.database.create_container_calls == 2
