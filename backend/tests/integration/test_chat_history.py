from pathlib import Path
from uuid import UUID

from httpx import AsyncClient, Response

from app.core.container import ProviderContainer
from app.domain.models.chat import MessageRole
from tests.support.sse import reconstruct_chat_response

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"


async def _upload(
    async_client: AsyncClient, *, filename: str, content_type: str, tags: list[str]
) -> Response:
    content = (SAMPLE_DOCS / filename).read_bytes()
    return await async_client.post(
        "/api/v1/documents/upload",
        files={"file": (filename, content, content_type)},
        data={"acl_tags": tags},
    )


async def test_follow_up_question_is_rewritten_into_a_standalone_query_before_retrieval(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    """Sprint 8 acceptance scenario: turn 1 establishes a topic, turn 2 is
    an ambiguous follow-up ("What about managers?") that only makes sense
    once resolved against turn 1. Verifies the rewritten query used for
    retrieval references the original topic, retrieval still finds the
    right chunks, the answer is grounded (not the no-match fallback), and
    conversation history stores the original messages, not the rewrite.
    """
    await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        tags=["AllEmployees"],
    )
    session_id = "conversation-1"

    turn1 = await async_client.post(
        "/api/v1/chat",
        json={"message": "Explain the remote work policy.", "session_id": session_id},
    )
    assert turn1.status_code == 200
    assert reconstruct_chat_response(turn1.text)["citations"]

    turn2 = await async_client.post(
        "/api/v1/chat", json={"message": "What about managers?", "session_id": session_id}
    )
    assert turn2.status_code == 200
    turn2_body = reconstruct_chat_response(turn2.text)

    # Retrieval was grounded, not a no-match fallback — the ambiguous
    # follow-up resolved to something retrievable.
    assert turn2_body["citations"]
    assert turn2_body["answer"] != "I couldn't find that information in the uploaded documents."

    # The rewritten query used for retrieval (visible via the audit log,
    # since the chat response itself never exposes it) is a standalone
    # question that still references the original topic.
    audit_response = await async_client.get("/api/v1/admin/audit-log")
    chat_entries = [
        entry for entry in audit_response.json() if entry["action"] == "chat.query"
    ]
    assert len(chat_entries) == 2
    turn2_entry = chat_entries[0]  # most recent first
    assert turn2_entry["query"] == "What about managers?"
    assert "remote work policy" in turn2_entry["rewritten_query"].lower()

    # Conversation history stores exactly what the user typed, never the
    # rewritten query.
    history = await test_container.chat_history.get_recent(session_id, limit=10)
    user_messages = [m.content for m in history if m.role == MessageRole.USER]
    assert user_messages == ["Explain the remote work policy.", "What about managers?"]


async def test_single_turn_question_still_works_exactly_as_before(
    async_client: AsyncClient,
) -> None:
    """Regression guard: a lone question (no prior history) must not be
    rewritten — Sprint 7 single-turn behavior is unchanged by Sprint 8."""
    await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        tags=["AllEmployees"],
    )

    response = await async_client.post(
        "/api/v1/chat", json={"message": "Explain the remote work policy."}
    )

    assert response.status_code == 200
    body = reconstruct_chat_response(response.text)
    assert body["citations"]

    audit_response = await async_client.get("/api/v1/admin/audit-log")
    [entry] = [e for e in audit_response.json() if e["action"] == "chat.query"]
    assert entry["query"] == "Explain the remote work policy."
    assert entry["rewritten_query"] == "Explain the remote work policy."


async def test_conversation_started_without_session_id_continues_correctly(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    """Developer-experience scenario: the first request omits session_id
    entirely (the real Swagger usage this was designed for, not a
    hand-picked test string). The generated UUID from turn 1's response is
    then reused for turn 2, and history loading + query rewriting must
    work exactly as if a caller-supplied session_id had been used from the
    start."""
    await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        tags=["AllEmployees"],
    )

    turn1 = await async_client.post(
        "/api/v1/chat", json={"message": "Explain the remote work policy."}
    )
    assert turn1.status_code == 200
    session_id = reconstruct_chat_response(turn1.text)["session_id"]
    UUID(session_id)  # raises if this isn't a real UUID

    turn2 = await async_client.post(
        "/api/v1/chat", json={"message": "What about managers?", "session_id": session_id}
    )
    assert turn2.status_code == 200
    turn2_body = reconstruct_chat_response(turn2.text)
    assert turn2_body["session_id"] == session_id
    assert turn2_body["citations"]

    audit_response = await async_client.get("/api/v1/admin/audit-log")
    chat_entries = [e for e in audit_response.json() if e["action"] == "chat.query"]
    assert len(chat_entries) == 2
    turn2_entry = chat_entries[0]  # most recent first
    assert turn2_entry["resource_id"] == session_id
    assert "remote work policy" in turn2_entry["rewritten_query"].lower()

    history = await test_container.chat_history.get_recent(session_id, limit=10)
    user_messages = [m.content for m in history if m.role == MessageRole.USER]
    assert user_messages == ["Explain the remote work policy.", "What about managers?"]
