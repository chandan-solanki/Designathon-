import pytest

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
