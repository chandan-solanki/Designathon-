from fastapi import HTTPException, Request

from app.core.container import ProviderContainer


def get_container(request: Request) -> ProviderContainer:
    """FastAPI dependency for routes that need the ProviderContainer.

    Not used by any route yet in Sprint 2 — providers land in Sprint 3+.
    Raises 503 rather than letting a None container reach a route handler.
    """
    container: ProviderContainer | None = request.app.state.container
    if container is None:
        raise HTTPException(status_code=503, detail=request.app.state.provider_error)
    return container
