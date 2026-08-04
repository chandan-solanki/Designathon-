from datetime import UTC, datetime, timedelta

import jwt
from httpx import AsyncClient

from tests.integration.conftest import TEST_JWT_SECRET
from tests.support.sse import reconstruct_chat_response


async def test_dev_login_returns_token_and_user_for_a_known_user(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/api/v1/auth/dev-login", json={"email": "employee@example.com"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"] == {"id": "employee@example.com", "groups": ["AllEmployees"]}


async def test_dev_login_returns_the_right_groups_for_each_seeded_user(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post(
        "/api/v1/auth/dev-login", json={"email": "finance@example.com"}
    )

    assert response.status_code == 200
    assert set(response.json()["user"]["groups"]) == {"Finance", "AllEmployees"}


async def test_dev_login_rejects_unknown_user_with_404(async_client: AsyncClient) -> None:
    response = await async_client.post(
        "/api/v1/auth/dev-login", json={"email": "nobody@example.com"}
    )

    assert response.status_code == 404


async def test_dev_login_token_authenticates_a_protected_route(async_client: AsyncClient) -> None:
    login = await async_client.post(
        "/api/v1/auth/dev-login", json={"email": "employee@example.com"}
    )
    token = login.json()["access_token"]

    response = await async_client.get(
        "/api/v1/documents", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200


async def test_protected_route_rejects_missing_token_with_401(async_client: AsyncClient) -> None:
    async_client.headers.pop("Authorization", None)

    response = await async_client.get("/api/v1/documents")

    assert response.status_code == 401


async def test_protected_route_rejects_invalid_token_with_401(async_client: AsyncClient) -> None:
    response = await async_client.get(
        "/api/v1/documents", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert response.status_code == 401


async def test_protected_route_rejects_expired_token_with_401(async_client: AsyncClient) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    expired_token = jwt.encode(
        {
            "sub": "employee@example.com",
            "email": "employee@example.com",
            "groups": ["AllEmployees"],
            "iat": int((past - timedelta(minutes=1)).timestamp()),
            "exp": int(past.timestamp()),
        },
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    response = await async_client.get(
        "/api/v1/documents", headers={"Authorization": f"Bearer {expired_token}"}
    )

    assert response.status_code == 401


async def test_chat_still_works_after_authentication(async_client: AsyncClient) -> None:
    """Regression guard (roadmap Sprint 9 §11 manual step 6): chat continues
    to work end to end once every route requires a bearer token."""
    response = await async_client.post("/api/v1/chat", json={"message": "hello"})

    assert response.status_code == 200
    assert reconstruct_chat_response(response.text)["session_id"]
