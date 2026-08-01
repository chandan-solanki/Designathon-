from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_200_with_providers_configured() -> None:
    """As of Sprint 5, every ProviderContainer field resolves against the
    real .env (llm/identity via their Unimplemented* placeholders — see
    core/container.py), so the app-level container is no longer None."""
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["providers_configured"] is True
    assert body["detail"] is None
