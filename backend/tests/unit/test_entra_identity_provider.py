"""Unit tests for EntraIdentityProvider, signing real RS256 JWTs against an
in-memory RSA keypair and injecting a fake PyJWKClient that resolves to
that keypair's public half — exercises the real jwt.decode()
signature/issuer/audience/expiry validation path (the part worth testing)
without a network call to a real Entra ID tenant.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.providers.azure.entra_identity_provider import EntraIdentityProvider

_TENANT_ID = "11111111-1111-1111-1111-111111111111"
_CLIENT_ID = "22222222-2222-2222-2222-222222222222"
_ISSUER = f"https://login.microsoftonline.com/{_TENANT_ID}/v2.0"


class _FakeSigningKey:
    def __init__(self, key: object) -> None:
        self.key = key


class _FakeJwksClient:
    def __init__(self, public_key: object) -> None:
        self._public_key = public_key
        self.calls = 0

    def get_signing_key_from_jwt(self, token: str) -> _FakeSigningKey:
        self.calls += 1
        return _FakeSigningKey(self._public_key)


def _keypair() -> tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def _token(
    private_key: rsa.RSAPrivateKey,
    *,
    claims: dict[str, Any] | None = None,
    audience: str = _CLIENT_ID,
    issuer: str = _ISSUER,
    expires_in: timedelta = timedelta(hours=1),
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "oid": "user-oid-123",
        "email": "alice@contoso.com",
        "groups": ["Finance", "AllEmployees"],
        "aud": audience,
        "iss": issuer,
        "iat": now,
        "nbf": now,
        "exp": now + expires_in,
    }
    if claims:
        payload.update(claims)
    return jwt.encode(payload, private_key, algorithm="RS256")


def _provider(jwks_client: _FakeJwksClient) -> EntraIdentityProvider:
    return EntraIdentityProvider(
        tenant_id=_TENANT_ID, client_id=_CLIENT_ID, jwks_client=jwks_client  # type: ignore[arg-type]
    )


async def test_validate_token_returns_user_context_for_a_valid_token() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))

    user = await provider.validate_token(_token(private_key))

    assert user.user_id == "user-oid-123"
    assert user.email == "alice@contoso.com"
    assert user.groups == ["Finance", "AllEmployees"]


async def test_validate_token_falls_back_to_sub_when_oid_is_absent() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, claims={"oid": None, "sub": "fallback-subject"})

    user = await provider.validate_token(token)

    assert user.user_id == "fallback-subject"


async def test_validate_token_falls_back_to_preferred_username_when_email_is_absent() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(
        private_key, claims={"email": None, "preferred_username": "alice@contoso.com"}
    )

    user = await provider.validate_token(token)

    assert user.email == "alice@contoso.com"


async def test_validate_token_defaults_to_empty_groups_when_claim_is_absent() -> None:
    """Covers both a token from an app registration with no groups claim
    configured, and Entra's >200-group "overage" case (see class
    docstring) — both omit `groups` entirely rather than sending [] ."""
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, claims={"groups": None})

    user = await provider.validate_token(token)

    assert user.groups == []


async def test_validate_token_rejects_wrong_audience() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, audience="some-other-client-id")

    with pytest.raises(jwt.InvalidTokenError):
        await provider.validate_token(token)


async def test_validate_token_rejects_wrong_issuer() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, issuer="https://login.microsoftonline.com/some-other-tenant/v2.0")

    with pytest.raises(jwt.InvalidTokenError):
        await provider.validate_token(token)


async def test_validate_token_rejects_an_expired_token() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, expires_in=timedelta(hours=-1))

    with pytest.raises(jwt.ExpiredSignatureError):
        await provider.validate_token(token)


async def test_validate_token_rejects_a_token_signed_by_a_different_key() -> None:
    private_key, _ = _keypair()
    _, other_public_key = _keypair()
    provider = _provider(_FakeJwksClient(other_public_key))
    token = _token(private_key)

    with pytest.raises(jwt.InvalidTokenError):
        await provider.validate_token(token)


async def test_validate_token_rejects_a_token_missing_email_claims() -> None:
    private_key, public_key = _keypair()
    provider = _provider(_FakeJwksClient(public_key))
    token = _token(private_key, claims={"email": None})

    with pytest.raises(jwt.InvalidTokenError, match="email"):
        await provider.validate_token(token)


async def test_validate_token_uses_the_jwks_client_to_resolve_the_signing_key() -> None:
    private_key, public_key = _keypair()
    jwks_client = _FakeJwksClient(public_key)
    provider = _provider(jwks_client)

    await provider.validate_token(_token(private_key))

    assert jwks_client.calls == 1


async def test_dev_login_raises_not_implemented() -> None:
    provider = _provider(_FakeJwksClient(_keypair()[1]))

    with pytest.raises(NotImplementedError, match="Entra"):
        await provider.dev_login("alice@contoso.com")
