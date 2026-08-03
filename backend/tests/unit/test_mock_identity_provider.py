from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.providers.local.mock_identity_provider import MockIdentityProvider

_SECRET = "unit-test-secret"


def test_constructor_rejects_empty_secret() -> None:
    with pytest.raises(ValueError, match="DEV_JWT_SECRET"):
        MockIdentityProvider(jwt_secret="")


async def test_dev_login_returns_a_token_for_a_known_user() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)

    token = await provider.dev_login("employee@example.com")

    assert isinstance(token, str)
    assert token


async def test_dev_login_raises_key_error_for_an_unknown_user() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)

    with pytest.raises(KeyError):
        await provider.dev_login("nobody@example.com")


async def test_validate_token_returns_user_context_matching_the_seeded_user() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)
    token = await provider.dev_login("hr@example.com")

    user = await provider.validate_token(token)

    assert user.user_id == "hr@example.com"
    assert user.email == "hr@example.com"
    assert user.groups == ["HR", "AllEmployees"]


async def test_validate_token_reflects_each_seeded_users_distinct_groups() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)

    admin = await provider.validate_token(await provider.dev_login("admin@example.com"))
    finance = await provider.validate_token(await provider.dev_login("finance@example.com"))
    employee = await provider.validate_token(await provider.dev_login("employee@example.com"))

    assert set(admin.groups) == {"Admin", "Finance", "HR", "AllEmployees"}
    assert set(finance.groups) == {"Finance", "AllEmployees"}
    assert set(employee.groups) == {"AllEmployees"}


async def test_validate_token_rejects_a_token_signed_with_a_different_secret() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)
    other_provider = MockIdentityProvider(jwt_secret="a-different-secret")
    token = await other_provider.dev_login("employee@example.com")

    with pytest.raises(jwt.InvalidTokenError):
        await provider.validate_token(token)


async def test_validate_token_rejects_a_malformed_token() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)

    with pytest.raises(jwt.InvalidTokenError):
        await provider.validate_token("not-a-real-jwt")


async def test_validate_token_rejects_an_expired_token() -> None:
    provider = MockIdentityProvider(jwt_secret=_SECRET)
    past = datetime.now(UTC) - timedelta(hours=1)
    expired_token = jwt.encode(
        {
            "sub": "employee@example.com",
            "email": "employee@example.com",
            "groups": ["AllEmployees"],
            "iat": int((past - timedelta(minutes=1)).timestamp()),
            "exp": int(past.timestamp()),
        },
        _SECRET,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        await provider.validate_token(expired_token)
