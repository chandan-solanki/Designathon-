from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

from httpx import AsyncClient, Response

from app.core.container import ProviderContainer
from app.domain.models.chat import MessageRole
from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE
from tests.support.sse import parse_sse_events, reconstruct_chat_response

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"

LoginHeaders = Callable[[str], Awaitable[dict[str, str]]]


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
    body = reconstruct_chat_response(response.text)
    assert body["answer"] == "Grounded answer to: security policy [1]"
    assert body["citations"]
    citation = body["citations"][0]
    assert set(citation.keys()) == {"document_id", "filename", "page_number", "section_heading"}
    assert body["session_id"]


async def test_chat_on_empty_corpus_returns_fixed_fallback_and_no_citations(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": "anything at all"})

    assert response.status_code == 200
    body = reconstruct_chat_response(response.text)
    assert body["answer"] == NO_ANSWER_RESPONSE
    assert body["citations"] == []
    assert body["session_id"]


async def test_chat_rejects_blank_message_with_422(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": ""})

    assert response.status_code == 422


async def test_chat_generates_a_new_session_id_when_omitted(async_client: AsyncClient) -> None:
    first = await async_client.post("/api/v1/chat", json={"message": "hello"})
    second = await async_client.post("/api/v1/chat", json={"message": "hello again"})

    first_session_id = reconstruct_chat_response(first.text)["session_id"]
    second_session_id = reconstruct_chat_response(second.text)["session_id"]
    assert first_session_id != second_session_id


async def test_chat_generated_session_id_is_a_real_uuid(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    # Raises ValueError if this isn't a real UUID — guards against Swagger's
    # generic "string" placeholder ever being mistaken for a generated id.
    UUID(str(reconstruct_chat_response(response.text)["session_id"]))


async def test_chat_reuses_the_provided_session_id(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/v1/chat", json={"message": "hello", "session_id": "session-abc"}
    )

    assert reconstruct_chat_response(response.text)["session_id"] == "session-abc"


async def test_chat_omitting_session_id_key_entirely_still_works(
    async_client: AsyncClient,
) -> None:
    """Request body has no "session_id" key at all (the real first-message
    Swagger example) — not just session_id: null."""
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    assert response.status_code == 200
    body = reconstruct_chat_response(response.text)
    UUID(str(body["session_id"]))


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
    answer_length = len(str(reconstruct_chat_response(chat_response.text)["answer"]))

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
    answer = reconstruct_chat_response(response.text)["answer"]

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


# --- Sprint 10: SSE transport -------------------------------------------------


async def test_chat_response_is_server_sent_events(async_client: AsyncClient) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")


async def test_chat_stream_emits_token_events_followed_by_one_terminal_citations_event(
    async_client: AsyncClient,
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    response = await async_client.post("/api/v1/chat", json={"message": "security policy"})

    events = parse_sse_events(response.text)
    assert events, "expected at least the terminal citations event"
    *token_events, last_event = events
    assert all(name == "token" for name, _ in token_events)
    assert all("token" in data for _, data in token_events)
    event_name, data = last_event
    assert event_name == "citations"
    assert {"citations", "session_id"} <= data.keys()


async def test_chat_rejects_missing_token_with_401_before_streaming_starts(
    async_client: AsyncClient,
) -> None:
    """Roadmap §7 risk: SSE + auth ordering — an unauthenticated request
    must never see a 200 text/event-stream response with the rejection
    smuggled inside the stream body."""
    async_client.headers.pop("Authorization", None)

    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    assert response.status_code == 401
    assert not response.headers["content-type"].startswith("text/event-stream")


async def test_chat_rejects_invalid_token_with_401_before_streaming_starts(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/api/v1/chat",
        json={"message": "hello"},
        headers={"Authorization": "Bearer not-a-real-token"},
    )

    assert response.status_code == 401
    assert not response.headers["content-type"].startswith("text/event-stream")


# --- Sprint 10: GET /chat/sessions, GET /chat/sessions/{id}/messages ---------


async def test_list_sessions_is_empty_before_any_conversation(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/chat/sessions")

    assert response.status_code == 200
    assert response.json() == []


async def test_list_sessions_returns_the_callers_sessions_most_recently_active_first(
    async_client: AsyncClient,
) -> None:
    await async_client.post("/api/v1/chat", json={"message": "first", "session_id": "s1"})
    await async_client.post("/api/v1/chat", json={"message": "second", "session_id": "s2"})

    response = await async_client.get("/api/v1/chat/sessions")

    assert response.status_code == 200
    sessions = response.json()
    assert [s["id"] for s in sessions] == ["s2", "s1"]
    assert [s["title"] for s in sessions] == ["second", "first"]


async def test_list_sessions_does_not_include_other_users_sessions(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    hr_headers = await login_headers("hr@example.com")
    await async_client.post(
        "/api/v1/chat", json={"message": "hr question", "session_id": "hr-session"},
        headers=hr_headers,
    )

    finance_headers = await login_headers("finance@example.com")
    response = await async_client.get("/api/v1/chat/sessions", headers=finance_headers)

    assert response.status_code == 200
    assert response.json() == []


async def test_get_session_messages_returns_full_turn_history_oldest_first(
    async_client: AsyncClient,
) -> None:
    await async_client.post(
        "/api/v1/chat", json={"message": "first question", "session_id": "session-thread"}
    )
    await async_client.post(
        "/api/v1/chat", json={"message": "second question", "session_id": "session-thread"}
    )

    response = await async_client.get("/api/v1/chat/sessions/session-thread/messages")

    assert response.status_code == 200
    messages = response.json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert [m["content"] for m in messages if m["role"] == "user"] == [
        "first question",
        "second question",
    ]


async def test_get_session_messages_404s_for_an_unknown_session_id(
    async_client: AsyncClient,
) -> None:
    response = await async_client.get("/api/v1/chat/sessions/does-not-exist/messages")

    assert response.status_code == 404


async def test_get_session_messages_404s_for_a_session_owned_by_another_user(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    hr_headers = await login_headers("hr@example.com")
    await async_client.post(
        "/api/v1/chat", json={"message": "hr question", "session_id": "hr-only-session"},
        headers=hr_headers,
    )

    finance_headers = await login_headers("finance@example.com")
    response = await async_client.get(
        "/api/v1/chat/sessions/hr-only-session/messages", headers=finance_headers
    )

    assert response.status_code == 404
