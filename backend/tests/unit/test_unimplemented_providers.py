import pytest

from app.providers.local.unimplemented_identity_provider import UnimplementedIdentityProvider
from app.providers.local.unimplemented_llm_service import UnimplementedLLMService


async def test_llm_complete_raises_not_implemented() -> None:
    service = UnimplementedLLMService()

    with pytest.raises(NotImplementedError, match="OpenAILLMService"):
        await service.complete([])


async def test_llm_stream_complete_raises_not_implemented() -> None:
    service = UnimplementedLLMService()

    with pytest.raises(NotImplementedError, match="OpenAILLMService"):
        async for _ in service.stream_complete([]):
            pass


async def test_identity_validate_token_raises_not_implemented() -> None:
    provider = UnimplementedIdentityProvider()

    with pytest.raises(NotImplementedError, match="Sprint 8"):
        await provider.validate_token("token")


async def test_identity_dev_login_raises_not_implemented() -> None:
    provider = UnimplementedIdentityProvider()

    with pytest.raises(NotImplementedError, match="Sprint 8"):
        await provider.dev_login("alice")
