from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    providers_configured: bool
    detail: str | None = None


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Always 200 (liveness) — provider wiring status is reported separately
    so the app can boot and be probed before Sprint 3+ supplies providers."""
    providers_configured = request.app.state.container is not None
    return HealthResponse(
        status="ok",
        providers_configured=providers_configured,
        detail=None if providers_configured else request.app.state.provider_error,
    )
