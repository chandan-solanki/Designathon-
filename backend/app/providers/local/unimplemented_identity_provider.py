from app.domain.interfaces.identity_provider import IdentityProvider
from app.domain.models.user import UserContext

_MESSAGE = "MockIdentityProvider lands in Sprint 8."


class UnimplementedIdentityProvider(IdentityProvider):
    """Placeholder satisfying the IdentityProvider ABC so ProviderContainer
    can be fully constructed before a real implementation exists. Sprint 5
    wires no route that calls this — auth is explicitly out of scope until
    Sprint 8 (see roadmap §21)."""

    async def validate_token(self, token: str) -> UserContext:
        raise NotImplementedError(_MESSAGE)

    async def dev_login(self, user_id: str) -> str:
        raise NotImplementedError(_MESSAGE)
