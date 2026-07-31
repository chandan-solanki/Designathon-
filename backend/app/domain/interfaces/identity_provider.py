from abc import ABC, abstractmethod

from app.domain.models.user import UserContext


class IdentityProvider(ABC):
    """Local: MockIdentityProvider (dev-login). Azure: EntraIdIdentityProvider.
    Both produce the same UserContext, so retrieval/security-trimming code
    never needs to know which one is active (see roadmap §8)."""

    @abstractmethod
    async def validate_token(self, token: str) -> UserContext:
        ...

    @abstractmethod
    async def dev_login(self, user_id: str) -> str:
        """Local-only: issues a token for a seeded mock user. Azure/Entra
        implementations raise NotImplementedError — the /auth/dev-login route
        is itself disabled whenever PROVIDER_IDENTITY=entra (see roadmap §7)."""
