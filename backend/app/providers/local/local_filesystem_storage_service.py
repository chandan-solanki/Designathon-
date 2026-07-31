import asyncio
from pathlib import Path

from app.domain.interfaces.storage_service import StorageService

_URI_SCHEME = "local://"


class LocalFilesystemStorageService(StorageService):
    """Stores files under a local base directory. URIs look like
    "local://<path>", where <path> is relative to that base directory.

    File I/O runs via asyncio.to_thread so it never blocks the event loop,
    per the "avoid blocking calls in request handlers" convention.
    """

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    async def upload(self, content: bytes, path: str) -> str:
        target = self._resolve(path)
        await asyncio.to_thread(self._write, target, content)
        return f"{_URI_SCHEME}{path}"

    async def download(self, uri: str) -> bytes:
        target = self._resolve(self._strip_scheme(uri))
        return await asyncio.to_thread(target.read_bytes)

    async def delete(self, uri: str) -> None:
        target = self._resolve(self._strip_scheme(uri))
        await asyncio.to_thread(target.unlink, True)

    def _resolve(self, path: str) -> Path:
        candidate = (self._base_dir / path).resolve()
        if candidate != self._base_dir and self._base_dir not in candidate.parents:
            raise ValueError(f"path escapes storage root: {path!r}")
        return candidate

    @staticmethod
    def _strip_scheme(uri: str) -> str:
        if not uri.startswith(_URI_SCHEME):
            raise ValueError(f"unsupported URI scheme: {uri!r}")
        return uri[len(_URI_SCHEME) :]

    @staticmethod
    def _write(target: Path, content: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
