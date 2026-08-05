"""Roadmap Sprint 14 §1/§2: every error response shares one JSON envelope
({error, message, detail, request_id}) and every response — success or
error — carries an X-Request-ID header."""

from httpx import AsyncClient


async def test_every_response_carries_a_request_id_header(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.headers["x-request-id"]


async def test_an_inbound_request_id_is_echoed_back_unchanged(async_client: AsyncClient) -> None:
    response = await async_client.get(
        "/api/v1/health", headers={"X-Request-ID": "caller-supplied-id-123"}
    )

    assert response.headers["x-request-id"] == "caller-supplied-id-123"


async def test_document_not_found_returns_the_standard_error_envelope(
    async_client: AsyncClient,
) -> None:
    response = await async_client.get("/api/v1/documents/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "DocumentNotFoundError"
    assert "does-not-exist" in body["message"]
    assert body["detail"] == body["message"]
    assert body["request_id"]
    assert response.headers["x-request-id"] == body["request_id"]


async def test_missing_bearer_token_returns_the_standard_error_envelope(
    async_client: AsyncClient,
) -> None:
    async_client.headers.pop("Authorization", None)

    response = await async_client.get("/api/v1/documents")

    assert response.status_code == 401
    body = response.json()
    assert body["error"] == "Unauthorized"
    assert body["detail"] == "Missing bearer token"
    assert body["message"] == "Missing bearer token"
    assert body["request_id"]


async def test_validation_error_returns_the_standard_error_envelope_with_field_detail(
    async_client: AsyncClient,
) -> None:
    response = await async_client.post("/api/v1/chat", json={"message": ""})

    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "ValidationError"
    assert isinstance(body["detail"], list)  # preserves FastAPI's default field-error shape
    assert body["request_id"]


async def test_unknown_route_returns_the_standard_error_envelope(
    async_client: AsyncClient,
) -> None:
    response = await async_client.get("/api/v1/this-route-does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "NotFound"
    assert body["request_id"]
