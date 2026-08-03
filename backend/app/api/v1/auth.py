from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_container
from app.core.container import ProviderContainer

router = APIRouter(prefix="/auth", tags=["auth"])


class DevLoginRequest(BaseModel):
    email: str = Field(min_length=1)


class DevLoginUser(BaseModel):
    id: str
    groups: list[str]


class DevLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: DevLoginUser


@router.post("/dev-login", response_model=DevLoginResponse)
async def dev_login(
    request: DevLoginRequest,
    container: Annotated[ProviderContainer, Depends(get_container)],
) -> DevLoginResponse:
    """Local-only dev login (roadmap Sprint 9): issues a JWT for a seeded
    MockIdentityProvider user, keyed by email. Unknown emails get a 404 —
    there is no self-registration, only the fixed seed catalog. Once
    PROVIDER_IDENTITY=entra, MockIdentityProvider (and this route's 404
    path) is never reached: build_container() itself raises
    NotImplementedError for the real Entra provider, so the whole app
    reports unconfigured (503) rather than silently keeping dev-login alive.
    """
    try:
        token = await container.identity.dev_login(request.email)
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown user") from None

    user = await container.identity.validate_token(token)
    return DevLoginResponse(
        access_token=token,
        user=DevLoginUser(id=user.user_id, groups=user.groups),
    )
