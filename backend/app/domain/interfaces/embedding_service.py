from abc import ABC, abstractmethod


class EmbeddingService(ABC):
    """Local: OpenAI API (text-embedding-3-small). Azure: Azure OpenAI."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        ...
