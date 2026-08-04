"""Backend-only proof that Phases A-C (roadmap §1) are complete end to end:
dev-login -> upload a tagged document -> ask a question -> receive a
streamed, cited answer that actually references the uploaded document —
run for two different mock users whose group membership produces two
different, correct results (roadmap Sprint 10 Task 4)."""

from pathlib import Path

from httpx import AsyncClient

from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE
from tests.support.sse import reconstruct_chat_response

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"


async def _dev_login(async_client: AsyncClient, email: str) -> dict[str, str]:
    """Exercises the real HTTP dev-login route (not
    `ProviderContainer.identity.dev_login()` directly) so this test proves
    the auth API, not just the identity provider behind it."""
    response = await async_client.post("/api/v1/auth/dev-login", json={"email": email})
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_full_stack_chat_flow_gives_different_users_different_grounded_results(
    async_client: AsyncClient,
) -> None:
    finance_headers = await _dev_login(async_client, "finance@example.com")
    hr_headers = await _dev_login(async_client, "hr@example.com")

    content = (SAMPLE_DOCS / "it_security_policy.pdf").read_bytes()
    upload = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("it_security_policy.pdf", content, "application/pdf")},
        data={"acl_tags": ["Finance"]},
        headers=finance_headers,
    )
    assert upload.status_code in (200, 201)

    # --- Finance user: has access to the Finance-tagged document ---------
    finance_response = await async_client.post(
        "/api/v1/chat",
        json={"message": "security policy", "session_id": "finance-session"},
        headers=finance_headers,
    )
    assert finance_response.status_code == 200
    assert finance_response.headers["content-type"].startswith("text/event-stream")
    finance_body = reconstruct_chat_response(finance_response.text)

    assert finance_body["answer"] != NO_ANSWER_RESPONSE
    assert finance_body["citations"], "finance@example.com should see the Finance-tagged document"
    assert finance_body["citations"][0]["filename"] == "it_security_policy.pdf"

    # --- HR user: no Finance group membership -> no access at all --------
    hr_response = await async_client.post(
        "/api/v1/chat",
        json={"message": "security policy", "session_id": "hr-session"},
        headers=hr_headers,
    )
    assert hr_response.status_code == 200
    hr_body = reconstruct_chat_response(hr_response.text)

    assert hr_body["answer"] == NO_ANSWER_RESPONSE
    assert hr_body["citations"] == []

    # --- Sessions/history round-trip through the new Sprint 10 routes ----
    finance_sessions = await async_client.get("/api/v1/chat/sessions", headers=finance_headers)
    assert finance_sessions.status_code == 200
    assert [s["id"] for s in finance_sessions.json()] == ["finance-session"]
    assert finance_sessions.json()[0]["title"] == "security policy"

    hr_sessions = await async_client.get("/api/v1/chat/sessions", headers=hr_headers)
    assert [s["id"] for s in hr_sessions.json()] == ["hr-session"]

    finance_messages = await async_client.get(
        "/api/v1/chat/sessions/finance-session/messages", headers=finance_headers
    )
    assert finance_messages.status_code == 200
    assert [m["role"] for m in finance_messages.json()] == ["user", "assistant"]
    assert finance_messages.json()[0]["content"] == "security policy"
    assert finance_messages.json()[1]["content"] == finance_body["answer"]

    # HR can't read finance's conversation by guessing its session id.
    cross_user_read = await async_client.get(
        "/api/v1/chat/sessions/finance-session/messages", headers=hr_headers
    )
    assert cross_user_read.status_code == 404
