from pathlib import Path

import pytest

from app.providers.local.local_filesystem_storage_service import LocalFilesystemStorageService


async def test_upload_download_delete_roundtrip(tmp_path: Path) -> None:
    service = LocalFilesystemStorageService(base_dir=tmp_path)

    uri = await service.upload(b"hello world", "docs/example.txt")
    assert uri == "local://docs/example.txt"
    assert (tmp_path / "docs" / "example.txt").read_bytes() == b"hello world"

    content = await service.download(uri)
    assert content == b"hello world"

    await service.delete(uri)
    with pytest.raises(FileNotFoundError):
        await service.download(uri)


async def test_delete_is_idempotent_for_missing_file(tmp_path: Path) -> None:
    service = LocalFilesystemStorageService(base_dir=tmp_path)

    await service.delete("local://never-uploaded.txt")  # must not raise


async def test_upload_rejects_path_traversal_outside_base_dir(tmp_path: Path) -> None:
    service = LocalFilesystemStorageService(base_dir=tmp_path)

    with pytest.raises(ValueError, match="escapes storage root"):
        await service.upload(b"x", "../outside.txt")


async def test_download_rejects_unsupported_uri_scheme(tmp_path: Path) -> None:
    service = LocalFilesystemStorageService(base_dir=tmp_path)

    with pytest.raises(ValueError, match="unsupported URI scheme"):
        await service.download("azure://blob/example.txt")
