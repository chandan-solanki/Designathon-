from abc import ABC, abstractmethod


class StorageService(ABC):
    """Raw file storage. Local: filesystem. Azure: Blob Storage."""

    @abstractmethod
    async def upload(self, content: bytes, path: str) -> str:
        """Stores content and returns its URI."""

    @abstractmethod
    async def download(self, uri: str) -> bytes:
        ...

    @abstractmethod
    async def delete(self, uri: str) -> None:
        ...
