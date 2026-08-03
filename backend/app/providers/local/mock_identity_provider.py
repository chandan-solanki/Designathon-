from datetime import UTC, datetime, timedelta

import jwt

from app.domain.interfaces.identity_provider import IdentityProvider
from app.domain.models.user import MockUser, UserContext

_ALGORITHM = "HS256"
_TOKEN_TTL = timedelta(hours=8)

# Local dev-only user catalog (roadmap Sprint 9 §2) — never a real user
# database, just enough seeded identities with distinct/overlapping group
# membership to exercise ACL security trimming end to end.
_MOCK_USERS: dict[str, MockUser] = {
    "admin@example.com": MockUser(
        id="admin@example.com",
        email="admin@example.com",
        display_name="Admin User",
        groups=["Admin", "Finance", "HR", "AllEmployees"],
    ),
    "hr@example.com": MockUser(
        id="hr@example.com",
        email="hr@example.com",
        display_name="HR User",
        groups=["HR", "AllEmployees"],
    ),
    "finance@example.com": MockUser(
        id="finance@example.com",
        email="finance@example.com",
        display_name="Finance User",
        groups=["Finance", "AllEmployees"],
    ),
    "employee@example.com": MockUser(
        id="employee@example.com",
        email="employee@example.com",
        display_name="Employee User",
        groups=["AllEmployees"],
    ),
}


class MockIdentityProvider(IdentityProvider):
    """Local-only identity provider (roadmap Sprint 9): a small in-memory
    user catalog plus locally-signed HS256 JWTs, so ACL security trimming
    is exercised for real without an Entra ID tenant. Azure phase swaps this
    for EntraIdIdentityProvider behind the same IdentityProvider ABC — both
    produce the same UserContext, so retrieval code never changes.
    """

    def __init__(self, jwt_secret: str) -> None:
        if not jwt_secret:
            raise ValueError(
                "DEV_JWT_SECRET must be set to use MockIdentityProvider "
                "(see backend/.env.example)."
            )
        self._jwt_secret = jwt_secret

    async def dev_login(self, user_id: str) -> str:
        user = _MOCK_USERS.get(user_id)
        if user is None:
            raise KeyError(user_id)

        now = datetime.now(UTC)
        payload = {
            "sub": user.id,
            "email": user.email,
            "groups": user.groups,
            "iat": int(now.timestamp()),
            "exp": int((now + _TOKEN_TTL).timestamp()),
        }
        return jwt.encode(payload, self._jwt_secret, algorithm=_ALGORITHM)

    async def validate_token(self, token: str) -> UserContext:
        # Raises jwt.ExpiredSignatureError / jwt.InvalidTokenError (and
        # subclasses) on a bad token — left to propagate uncaught. Sprint 9's
        # core/security.py maps any such failure to a 401, the same way it
        # will for EntraIdIdentityProvider's own (different) exception types.
        payload = jwt.decode(token, self._jwt_secret, algorithms=[_ALGORITHM])
        return UserContext(
            user_id=payload["sub"], email=payload["email"], groups=payload["groups"]
        )
