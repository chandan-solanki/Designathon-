from datetime import UTC, datetime
from typing import Any

from azure.cosmos.aio import ContainerProxy, CosmosClient

from app.domain.interfaces.chat_history_repository import ChatHistoryRepository
from app.domain.models.chat import ChatMessage, ChatSession, MessageRole
from app.domain.models.citation import Citation
from app.providers.azure._cosmos_bootstrap import LazyCosmosContainer
from app.providers.azure._cosmos_datetime import from_iso, to_iso

_SESSIONS_CONTAINER = "chat_sessions"
_SESSIONS_PARTITION_KEY_PATH = "/user_id"
_MESSAGES_CONTAINER = "chat_messages"
_MESSAGES_PARTITION_KEY_PATH = "/session_id"


class CosmosChatHistoryRepository(ChatHistoryRepository):
    """Azure Cosmos DB-backed ChatHistoryRepository (roadmap Sprint 15 §6)
    — the Azure counterpart to SqliteChatHistoryRepository, across two
    containers mirroring that sibling's two tables:

      - chat_sessions, partition key /user_id — list_sessions(user_id) is
        always scoped to one user, a single-partition query.
      - chat_messages, partition key /session_id — get_recent(session_id,
        ...) is always scoped to one session, likewise single-partition.

    ensure_session()'s existence check deliberately looks a session up by
    id alone (a small cross-partition query), not by (id, partition_key=
    user_id) — a session's `id` doesn't reveal its owning partition ahead
    of time, and looking it up under the *caller's* user_id would treat
    "exists, but under a different user" the same as "doesn't exist at
    all" and mint a colliding second item. This exactly mirrors
    SqliteChatHistoryRepository.ensure_session()'s own id-only lookup
    (`session.get(ChatSessionORM, session_id)`, which is likewise
    unscoped by user_id) rather than introducing new behavior.
    """

    def __init__(self, client: CosmosClient, database_name: str) -> None:
        self._sessions = LazyCosmosContainer(
            client, database_name, _SESSIONS_CONTAINER, _SESSIONS_PARTITION_KEY_PATH
        )
        self._messages = LazyCosmosContainer(
            client, database_name, _MESSAGES_CONTAINER, _MESSAGES_PARTITION_KEY_PATH
        )

    async def get_recent(self, session_id: str, limit: int) -> list[ChatMessage]:
        container = await self._messages.get()
        query = (
            "SELECT * FROM c WHERE c.session_id = @session_id "
            "ORDER BY c.created_at DESC OFFSET 0 LIMIT @limit"
        )
        parameters: list[dict[str, Any]] = [
            {"name": "@session_id", "value": session_id},
            {"name": "@limit", "value": limit},
        ]
        items = [
            item
            async for item in container.query_items(
                query=query, parameters=parameters, partition_key=session_id
            )
        ]
        return [_message_to_domain(item) for item in reversed(items)]

    async def save(self, message: ChatMessage) -> None:
        container = await self._messages.get()
        await container.upsert_item(_message_to_item(message))

    async def list_sessions(self, user_id: str) -> list[ChatSession]:
        container = await self._sessions.get()
        query = "SELECT * FROM c WHERE c.user_id = @user_id ORDER BY c.updated_at DESC"
        parameters: list[dict[str, Any]] = [{"name": "@user_id", "value": user_id}]
        items = [
            item
            async for item in container.query_items(
                query=query, parameters=parameters, partition_key=user_id
            )
        ]
        return [_session_to_domain(item) for item in items]

    async def ensure_session(
        self, session_id: str, user_id: str, title: str | None = None
    ) -> None:
        container = await self._sessions.get()
        now = to_iso(datetime.now(UTC))
        existing = await _find_session_item(container, session_id)
        if existing is None:
            await container.upsert_item(
                {
                    "id": session_id,
                    "user_id": user_id,
                    "title": title,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            return
        existing["updated_at"] = now
        await container.upsert_item(existing)


async def _find_session_item(container: ContainerProxy, session_id: str) -> dict[str, Any] | None:
    query = "SELECT * FROM c WHERE c.id = @id"
    parameters: list[dict[str, Any]] = [{"name": "@id", "value": session_id}]
    async for item in container.query_items(query=query, parameters=parameters):
        return dict(item)
    return None


def _message_to_item(message: ChatMessage) -> dict[str, Any]:
    return {
        "id": message.id,
        "session_id": message.session_id,
        "role": message.role.value,
        "content": message.content,
        "citations": [citation.model_dump() for citation in message.citations],
        "created_at": to_iso(message.created_at),
    }


def _message_to_domain(item: dict[str, Any]) -> ChatMessage:
    return ChatMessage(
        id=str(item["id"]),
        session_id=str(item["session_id"]),
        role=MessageRole(item["role"]),
        content=str(item["content"]),
        citations=[Citation.model_validate(citation) for citation in item.get("citations", [])],
        created_at=from_iso(str(item["created_at"])),
    )


def _session_to_domain(item: dict[str, Any]) -> ChatSession:
    return ChatSession(
        id=str(item["id"]),
        user_id=str(item["user_id"]),
        title=item.get("title"),
        created_at=from_iso(str(item["created_at"])),
        updated_at=from_iso(str(item["updated_at"])),
    )
