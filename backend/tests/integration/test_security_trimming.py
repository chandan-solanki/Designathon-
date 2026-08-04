from collections.abc import Awaitable, Callable
from pathlib import Path

from httpx import AsyncClient, Response

from app.domain.services.prompt_builder import NO_ANSWER_RESPONSE
from tests.support.sse import reconstruct_chat_response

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


async def test_hr_user_cannot_retrieve_finance_only_document(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["Finance"],
    )

    hr_headers = await login_headers("hr@example.com")
    response = await async_client.post(
        "/api/v1/search", json={"query": "security policy"}, headers=hr_headers
    )

    assert response.status_code == 200
    assert response.json()["results"] == []


async def test_finance_user_can_retrieve_finance_only_document(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["Finance"],
    )

    finance_headers = await login_headers("finance@example.com")
    response = await async_client.post(
        "/api/v1/search", json={"query": "security policy"}, headers=finance_headers
    )

    assert response.status_code == 200
    assert response.json()["results"]


async def test_finance_user_cannot_retrieve_hr_only_document(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        tags=["HR"],
    )

    finance_headers = await login_headers("finance@example.com")
    response = await async_client.post(
        "/api/v1/search", json={"query": "remote work policy"}, headers=finance_headers
    )

    assert response.status_code == 200
    assert response.json()["results"] == []


async def test_hr_user_can_retrieve_hr_only_document(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    await _upload(
        async_client,
        filename="remote_work_policy.docx",
        content_type=("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        tags=["HR"],
    )

    hr_headers = await login_headers("hr@example.com")
    response = await async_client.post(
        "/api/v1/search", json={"query": "remote work policy"}, headers=hr_headers
    )

    assert response.status_code == 200
    assert response.json()["results"]


async def test_all_employees_document_is_visible_to_every_seeded_user(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["AllEmployees"],
    )

    for email in [
        "admin@example.com",
        "hr@example.com",
        "finance@example.com",
        "employee@example.com",
    ]:
        headers = await login_headers(email)
        response = await async_client.post(
            "/api/v1/search", json={"query": "security policy"}, headers=headers
        )
        assert response.status_code == 200
        assert response.json()["results"], f"expected a result for {email}"


async def test_chat_falls_back_to_no_match_when_only_unauthorized_document_exists(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    """End-to-end proof that unauthorized chunks never reach PromptBuilder/
    the LLM (roadmap Sprint 9 §6) — not just that the search endpoint hides
    them."""
    await _upload(
        async_client,
        filename="it_security_policy.pdf",
        content_type="application/pdf",
        tags=["Finance"],
    )

    employee_headers = await login_headers("employee@example.com")
    response = await async_client.post(
        "/api/v1/chat", json={"message": "security policy"}, headers=employee_headers
    )

    assert response.status_code == 200
    body = reconstruct_chat_response(response.text)
    assert body["answer"] == NO_ANSWER_RESPONSE
    assert body["citations"] == []


async def test_audit_log_records_the_authenticated_users_id_not_a_placeholder(
    async_client: AsyncClient, login_headers: LoginHeaders
) -> None:
    hr_headers = await login_headers("hr@example.com")
    await async_client.post("/api/v1/search", json={"query": "anything"}, headers=hr_headers)

    audit_response = await async_client.get("/api/v1/admin/audit-log")

    entries = audit_response.json()
    search_entries = [e for e in entries if e["action"] == "search.query"]
    assert search_entries
    assert search_entries[0]["user_id"] == "hr@example.com"
    assert search_entries[0]["user_id"] != "local-dev-user"
