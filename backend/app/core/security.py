from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps import get_container
from app.core.container import ProviderContainer
from app.domain.models.user import UserContext

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> UserContext:
    """FastAPI dependency: reads `Authorization: Bearer <token>`, validates
    it via whichever IdentityProvider is active in ProviderContainer, and
    returns the resulting UserContext (roadmap Sprint 9). Works unchanged
    whether the active provider is MockIdentityProvider or (later)
    EntraIdIdentityProvider — routers never see which one issued the token.

    Depends on `get_container` (rather than reading `request.app.state`
    directly) so tests can swap in an isolated ProviderContainer the same
    way every other route dependency does, via
    `app.dependency_overrides[get_container]` (see
    tests/integration/conftest.py).

    Stashes the resolved user_id on `request.state.user_id` (roadmap
    Sprint 14 §3) purely so RequestContextMiddleware's access log can
    include it — no behavior here depends on that being set.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    try:
        user = await container.identity.validate_token(credentials.credentials)
    except Exception:
        # IdentityProvider is provider-agnostic — the specific exception
        # types a validator can raise (expired/malformed/wrong-signature
        # JWT today, JWKS/network errors from Entra later) aren't
        # enumerable here, so any validation failure is a 401, never a 500
        # (same broad-catch rationale as ChatService._rewrite_query).
        raise HTTPException(status_code=401, detail="Invalid or expired token") from None

    request.state.user_id = user.user_id
    return user
