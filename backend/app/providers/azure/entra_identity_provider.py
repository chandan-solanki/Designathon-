import asyncio
import logging
from typing import Any

import jwt
from jwt import PyJWKClient

from app.domain.interfaces.identity_provider import IdentityProvider
from app.domain.models.user import UserContext

_ISSUER_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}/v2.0"
_JWKS_URI_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
_ALGORITHM = "RS256"

_DEV_LOGIN_MESSAGE = (
    "EntraIdentityProvider issues no dev-login tokens — sign in via the real "
    "Microsoft Entra ID / MSAL flow instead (see IdentityProvider ABC docstring: "
    "'Azure/Entra implementations raise NotImplementedError')."
)

logger = logging.getLogger(__name__)


class EntraIdentityProvider(IdentityProvider):
    """Microsoft Entra ID-backed IdentityProvider (roadmap Sprint 15 §5) —
    the Azure counterpart to MockIdentityProvider. Validates a real Entra
    ID v2.0 access token's signature against the tenant's published JWKS
    (fetched once, then cached in-process by PyJWKClient — no per-request
    round trip after the first), and its `iss`/`aud`/`exp` claims, exactly
    the checks MockIdentityProvider's locally-signed HS256 JWTs already
    exercise ACL trimming against — both implementations produce the same
    UserContext, so retrieval/security-trimming code never needs to know
    which one is active (see app/domain/interfaces/identity_provider.py's
    docstring).

    A malformed/expired/wrong-audience token raises `jwt.InvalidTokenError`
    (or a subclass) uncaught — the same exception family
    MockIdentityProvider already lets propagate — which
    app/core/security.py's get_current_user() maps to a 401 with its
    existing broad `except Exception` (see that function's docstring:
    "the same way it will for EntraIdIdentityProvider's own (different)
    exception types"; here they end up being the *same* jwt.* types,
    which the broad catch handles identically either way).

    Known limitation: reads the `groups` claim directly from the token.
    Entra ID omits it (in favor of a `_claim_names`/`_claim_sources`
    "overage" indicator pointing at a separate Microsoft Graph call) once
    a user belongs to more than ~200 groups — out of scope for this
    sprint's migration; such a user validates with an empty `groups` list
    (deny-by-default for ACL trimming, not a crash) rather than their real
    membership. A production rollout with large group counts needs a
    Graph API `getMemberObjects` fallback here.
    """

    def __init__(
        self, tenant_id: str, client_id: str, jwks_client: PyJWKClient | None = None
    ) -> None:
        self._client_id = client_id
        self._issuer = _ISSUER_TEMPLATE.format(tenant_id=tenant_id)
        self._jwks_client = jwks_client or PyJWKClient(
            _JWKS_URI_TEMPLATE.format(tenant_id=tenant_id)
        )

    async def dev_login(self, user_id: str) -> str:
        raise NotImplementedError(_DEV_LOGIN_MESSAGE)

    async def validate_token(self, token: str) -> UserContext:
        # get_signing_key_from_jwt() does a (sync, internally cached) HTTPS
        # call to the JWKS endpoint on a cache miss — off-threaded so a
        # slow/first lookup never blocks the event loop (see "avoid
        # blocking calls in request handlers").
        signing_key = await asyncio.to_thread(self._jwks_client.get_signing_key_from_jwt, token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=[_ALGORITHM],
            audience=self._client_id,
            issuer=self._issuer,
        )
        return _to_user_context(payload)


def _to_user_context(payload: dict[str, Any]) -> UserContext:
    # `oid` (object id) is Microsoft's recommended stable per-user
    # identifier — stable across app registrations and token refreshes,
    # unlike `sub`, which is only guaranteed stable for one app. Falls
    # back to `sub` for a token that, unusually, omits `oid`.
    user_id = payload.get("oid") or payload.get("sub")
    if not user_id:
        raise jwt.InvalidTokenError("Entra ID token is missing both 'oid' and 'sub' claims")

    # `email` is an optional claim (added via the app registration's token
    # configuration); `preferred_username` and `upn` are near-universally
    # present on work/school account tokens as an email-shaped fallback.
    email = payload.get("email") or payload.get("preferred_username") or payload.get("upn")
    if not email:
        raise jwt.InvalidTokenError(
            "Entra ID token has no 'email', 'preferred_username', or 'upn' claim — "
            "add 'email' as an optional ID/access token claim in the app registration."
        )

    groups = payload.get("groups")
    if not isinstance(groups, list):
        groups = []  # missing entirely, or the >200-group overage case (see class docstring)

    return UserContext(
        user_id=str(user_id), email=str(email), groups=[str(group) for group in groups]
    )
