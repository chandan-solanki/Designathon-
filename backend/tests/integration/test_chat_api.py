from pathlib import Path
from uuid import UUID

from httpx import AsyncClient, Response

from app.core.container import ProviderContainer
from app.domain.models.chat import MessageRole
from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE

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


async def test_chat_returns_grounded_answer_with_citations_for_matching_query(
    async_client: AsyncClient,
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.post("/api/v1/chat", json={"message": "security policy"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Grounded answer to: security policy"
    assert body["citations"]
    citation = body["citations"][0]
    assert set(citation.keys()) == {"document_id", "filename", "page_number", "section_heading"}
    assert body["session_id"]


async def test_chat_on_empty_corpus_returns_fixed_fallback_and_no_citations(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": "anything at all"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == NO_ANSWER_RESPONSE
    assert body["citations"] == []
    assert body["session_id"]


async def test_chat_rejects_blank_message_with_422(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": ""})

    assert response.status_code == 422


async def test_chat_generates_a_new_session_id_when_omitted(async_client: AsyncClient) -> None:
    first = await async_client.post("/api/v1/chat", json={"message": "hello"})
    second = await async_client.post("/api/v1/chat", json={"message": "hello again"})

    assert first.json()["session_id"] != second.json()["session_id"]


async def test_chat_generated_session_id_is_a_real_uuid(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    # Raises ValueError if this isn't a real UUID — guards against Swagger's
    # generic "string" placeholder ever being mistaken for a generated id.
    UUID(response.json()["session_id"])


async def test_chat_reuses_the_provided_session_id(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/v1/chat", json={"message": "hello", "session_id": "session-abc"}
    )

    assert response.json()["session_id"] == "session-abc"


async def test_chat_omitting_session_id_key_entirely_still_works(
    async_client: AsyncClient,
) -> None:
    """Request body has no "session_id" key at all (the real first-message
    Swagger example) — not just session_id: null."""
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    assert response.status_code == 200
    assert "session_id" in response.json()
    UUID(response.json()["session_id"])


async def test_chat_records_audit_log_entry(async_client: AsyncClient) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    chat_response = await async_client.post(
        "/api/v1/chat", json={"message": "security policy", "session_id": "session-xyz"}
    )
    answer_length = len(chat_response.json()["answer"])

    audit_response = await async_client.get("/api/v1/admin/audit-log")

    entries = audit_response.json()
    chat_entries = [entry for entry in entries if entry["action"] == "chat.query"]
    assert len(chat_entries) == 1
    entry = chat_entries[0]
    assert entry["query"] == "security policy"
    assert entry["resource_id"] == "session-xyz"
    assert entry["retrieved_chunk_ids"]
    assert entry["latency_ms"] is not None
    assert entry["detail"] == f"answer_length={answer_length}"


async def test_chat_persists_the_conversation_turn_in_history(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.post(
        "/api/v1/chat", json={"message": "security policy", "session_id": "session-history"}
    )
    answer = response.json()["answer"]

    history = await test_container.chat_history.get_recent("session-history", limit=10)

    assert [m.role for m in history] == [MessageRole.USER, MessageRole.ASSISTANT]
    assert history[0].content == "security policy"
    assert history[1].content == answer
    assert history[1].citations


async def test_chat_persists_no_match_turn_in_history(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await async_client.post(
        "/api/v1/chat", json={"message": "anything at all", "session_id": "session-no-match"}
    )

    history = await test_container.chat_history.get_recent("session-no-match", limit=10)

    assert [m.content for m in history] == ["anything at all", NO_ANSWER_RESPONSE]
    assert history[1].citations == []


async def test_chat_accumulates_multiple_turns_in_the_same_session(
    async_client: AsyncClient, test_container: ProviderContainer
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    await async_client.post(
        "/api/v1/chat", json={"message": "first question", "session_id": "session-multi"}
    )
    await async_client.post(
        "/api/v1/chat", json={"message": "second question", "session_id": "session-multi"}
    )

    history = await test_container.chat_history.get_recent("session-multi", limit=10)

    assert len(history) == 4
    assert [m.content for m in history if m.role == MessageRole.USER] == [
        "first question",
        "second question",
    ]
