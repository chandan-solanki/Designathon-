"""Unit tests for AzureBlobStorageService, built against a minimal
in-memory fake of the BlobServiceClient surface it actually calls
(get_blob_client, get_container_client, credential, account_name, url).

azure-core's aio transport isn't the same kind of public, httpx-based
testing surface OllamaLLMService's raw httpx.AsyncClient is (see
test_ollama_embedding_service.py's httpx.MockTransport pattern) — faking
the client itself isolates this module's own translation logic (URI
scheme, StorageProviderError wrapping, lazy container bootstrap, SAS
signing) from Azure's own transport/retry internals, the same boundary
test_chroma_vector_search_service.py draws around its `_collection`
attribute.
"""

from collections.abc import AsyncIterator

import pytest
from azure.core.exceptions import HttpResponseError, ResourceExistsError, ResourceNotFoundError

from app.domain.exceptions import StorageProviderError
from app.providers.azure.azure_blob_storage import AzureBlobStorageService


class _FakeCredential:
    def __init__(self, account_key: str | None) -> None:
        self.account_key = account_key


class _FakeDownloader:
    def __init__(self, content: bytes) -> None:
        self._content = content

    async def readall(self) -> bytes:
        return self._content


class _FakeBlobClient:
    def __init__(self, store: dict[str, bytes], path: str) -> None:
        self._store = store
        self._path = path

    async def upload_blob(self, content: bytes, overwrite: bool = True) -> None:
        self._store[self._path] = content

    async def download_blob(self) -> _FakeDownloader:
        if self._path not in self._store:
            raise ResourceNotFoundError("not found")
        return _FakeDownloader(self._store[self._path])

    async def delete_blob(self) -> None:
        if self._path not in self._store:
            raise ResourceNotFoundError("not found")
        del self._store[self._path]


class _FakeContainerClient:
    def __init__(self, service: "_FakeBlobServiceClient") -> None:
        self._service = service

    async def create_container(self) -> None:
        self._service.create_container_calls += 1
        if self._service.fail_create_container:
            raise HttpResponseError("boom")
        if self._service.container_already_exists:
            raise ResourceExistsError("already exists")

    def list_blobs(self, name_starts_with: str | None = None) -> AsyncIterator["_Blob"]:
        async def _iter() -> AsyncIterator[_Blob]:
            for path in sorted(self._service.store):
                if name_starts_with is None or path.startswith(name_starts_with):
                    yield _Blob(path)

        return _iter()


class _Blob:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeBlobServiceClient:
    def __init__(
        self,
        *,
        account_key: str | None = "dGVzdGtleQ==",
        account_name: str = "testacct",
        container_already_exists: bool = False,
        fail_create_container: bool = False,
    ) -> None:
        self.credential = _FakeCredential(account_key)
        self.account_name = account_name
        self.url = f"https://{account_name}.blob.core.windows.net/"
        self.store: dict[str, bytes] = {}
        self.container_already_exists = container_already_exists
        self.fail_create_container = fail_create_container
        self.create_container_calls = 0

    def get_blob_client(self, container: str, blob: str) -> _FakeBlobClient:
        return _FakeBlobClient(self.store, blob)

    def get_container_client(self, container: str) -> _FakeContainerClient:
        return _FakeContainerClient(self)


def _service(client: _FakeBlobServiceClient | None = None) -> AzureBlobStorageService:
    return AzureBlobStorageService(
        connection_string="unused-because-client-is-injected",
        container_name="docs",
        client=client or _FakeBlobServiceClient(),  # type: ignore[arg-type]
    )


async def test_upload_then_download_round_trips_content() -> None:
    service = _service()

    uri = await service.upload(b"hello world", "doc-1/policy.pdf")
    content = await service.download(uri)

    assert uri == "azure://doc-1/policy.pdf"
    assert content == b"hello world"


async def test_download_missing_blob_raises_storage_provider_error() -> None:
    service = _service()

    with pytest.raises(StorageProviderError, match="not found"):
        await service.download("azure://missing.pdf")


async def test_download_rejects_an_unsupported_uri_scheme() -> None:
    service = _service()

    with pytest.raises(ValueError, match="unsupported URI scheme"):
        await service.download("local://foo.pdf")


async def test_delete_removes_an_existing_blob() -> None:
    client = _FakeBlobServiceClient()
    service = _service(client)
    await service.upload(b"content", "doc.pdf")

    await service.delete("azure://doc.pdf")

    assert "doc.pdf" not in client.store


async def test_delete_missing_blob_is_a_no_op() -> None:
    service = _service()

    await service.delete("azure://missing.pdf")  # must not raise


async def test_container_is_created_only_once_across_multiple_calls() -> None:
    client = _FakeBlobServiceClient()
    service = _service(client)

    await service.upload(b"a", "a.pdf")
    await service.upload(b"b", "b.pdf")
    await service.list_blobs()

    assert client.create_container_calls == 1


async def test_container_already_existing_is_not_an_error() -> None:
    client = _FakeBlobServiceClient(container_already_exists=True)
    service = _service(client)

    uri = await service.upload(b"content", "doc.pdf")

    assert uri == "azure://doc.pdf"


async def test_upload_wraps_an_http_response_error_in_storage_provider_error() -> None:
    client = _FakeBlobServiceClient(fail_create_container=True)
    service = _service(client)

    with pytest.raises(StorageProviderError, match="create_container failed"):
        await service.upload(b"content", "doc.pdf")


async def test_list_blobs_returns_uploaded_paths_matching_prefix() -> None:
    client = _FakeBlobServiceClient()
    service = _service(client)
    await service.upload(b"a", "doc-1/a.pdf")
    await service.upload(b"b", "doc-1/b.pdf")
    await service.upload(b"c", "doc-2/c.pdf")

    paths = await service.list_blobs(prefix="doc-1/")

    assert paths == ["doc-1/a.pdf", "doc-1/b.pdf"]


def test_generate_sas_url_raises_without_an_account_key() -> None:
    service = _service(_FakeBlobServiceClient(account_key=None))

    with pytest.raises(ValueError, match="account-key connection string"):
        service.generate_sas_url("azure://doc.pdf")


def test_generate_sas_url_produces_a_signed_readable_url() -> None:
    service = _service()

    url = service.generate_sas_url("azure://doc-1/policy.pdf")

    assert url.startswith("https://testacct.blob.core.windows.net/docs/doc-1/policy.pdf?")
    assert "sig=" in url
    assert "se=" in url  # expiry parameter


def test_generate_sas_url_rejects_an_unsupported_uri_scheme() -> None:
    service = _service()

    with pytest.raises(ValueError, match="unsupported URI scheme"):
        service.generate_sas_url("local://doc.pdf")
