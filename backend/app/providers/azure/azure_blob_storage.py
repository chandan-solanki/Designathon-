import asyncio
import logging
from datetime import UTC, datetime, timedelta

from azure.core.exceptions import HttpResponseError, ResourceExistsError, ResourceNotFoundError
from azure.storage.blob import BlobSasPermissions, generate_blob_sas
from azure.storage.blob.aio import BlobServiceClient

from app.domain.exceptions import StorageProviderError
from app.domain.interfaces.storage_service import StorageService

_URI_SCHEME = "azure://"
_DEFAULT_SAS_EXPIRY_MINUTES = 60

logger = logging.getLogger(__name__)


class AzureBlobStorageService(StorageService):
    """Azure Blob Storage-backed StorageService (roadmap Sprint 15 §2) —
    the Azure counterpart to LocalFilesystemStorageService. URIs look
    like "azure://<blob_name>", the same "<scheme>://<path>" shape
    LocalFilesystemStorageService uses, so nothing above StorageService
    (e.g. Document.storage_uri) needs to know which provider wrote it.

    The container is created on first use if it doesn't already exist
    (mirroring ChromaVectorSearchService's get_or_create_collection and
    SqliteDocumentMetadataRepository's create_all_sync bootstrap) so
    PROVIDER_STORAGE=azure works out of the box against a freshly
    provisioned, empty storage account — the same "just works" bar the
    local providers already clear.

    upload()/download()/delete() translate any azure.core
    HttpResponseError into StorageProviderError (see
    app/domain/exceptions.py), same pattern every other provider in this
    module follows, so callers never need to know this is backed by Blob
    Storage specifically. list_blobs()/generate_sas_url() are additional
    capability beyond the frozen StorageService ABC (roadmap Sprint 15
    §2's "List"/"SAS URL generation" features) — no current caller reaches
    them through ProviderContainer.storage (typed as the interface), but
    they're available for admin tooling or a future route that needs them.
    """

    def __init__(
        self,
        connection_string: str,
        container_name: str,
        client: BlobServiceClient | None = None,
    ) -> None:
        self._container_name = container_name
        self._client = client or BlobServiceClient.from_connection_string(connection_string)
        self._container_ready = False
        self._container_lock = asyncio.Lock()

    async def upload(self, content: bytes, path: str) -> str:
        await self._ensure_container()
        blob_client = self._client.get_blob_client(self._container_name, path)
        try:
            await blob_client.upload_blob(content, overwrite=True)
        except HttpResponseError as exc:
            raise _wrap(exc, "upload", path) from exc
        return f"{_URI_SCHEME}{path}"

    async def download(self, uri: str) -> bytes:
        path = _strip_scheme(uri)
        blob_client = self._client.get_blob_client(self._container_name, path)
        try:
            downloader = await blob_client.download_blob()
            return await downloader.readall()
        except ResourceNotFoundError as exc:
            raise StorageProviderError(f"Blob not found: {uri!r}") from exc
        except HttpResponseError as exc:
            raise _wrap(exc, "download", path) from exc

    async def delete(self, uri: str) -> None:
        path = _strip_scheme(uri)
        blob_client = self._client.get_blob_client(self._container_name, path)
        try:
            await blob_client.delete_blob()
        except ResourceNotFoundError:
            return  # matches LocalFilesystemStorageService.delete()'s Path.unlink(missing_ok=True)
        except HttpResponseError as exc:
            raise _wrap(exc, "delete", path) from exc

    async def list_blobs(self, prefix: str | None = None) -> list[str]:
        await self._ensure_container()
        container_client = self._client.get_container_client(self._container_name)
        try:
            return [
                blob.name async for blob in container_client.list_blobs(name_starts_with=prefix)
            ]
        except HttpResponseError as exc:
            raise _wrap(exc, "list", prefix or "") from exc

    def generate_sas_url(
        self, uri: str, *, expiry_minutes: int = _DEFAULT_SAS_EXPIRY_MINUTES
    ) -> str:
        """Read-only SAS URL for `uri`, valid for `expiry_minutes`. Requires
        a connection string carrying an account key (true for the default
        Azure Portal-issued connection string) — raises ValueError for a
        key-less credential (e.g. a SAS-token-only connection string or
        DefaultAzureCredential), since a user-delegation SAS would need an
        async AAD token request this sync helper deliberately doesn't make.
        """
        account_key = getattr(self._client.credential, "account_key", None)
        account_name = self._client.account_name
        if not account_key or not account_name:
            raise ValueError(
                "generate_sas_url() requires an account-key connection string "
                "(AZURE_STORAGE_CONNECTION_STRING) — the configured credential has no key "
                "to sign with."
            )
        path = _strip_scheme(uri)
        token = generate_blob_sas(
            account_name=account_name,
            container_name=self._container_name,
            blob_name=path,
            account_key=account_key,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.now(UTC) + timedelta(minutes=expiry_minutes),
        )
        return f"{self._client.url.rstrip('/')}/{self._container_name}/{path}?{token}"

    async def _ensure_container(self) -> None:
        if self._container_ready:
            return
        async with self._container_lock:
            if self._container_ready:
                return
            container_client = self._client.get_container_client(self._container_name)
            try:
                await container_client.create_container()
            except ResourceExistsError:
                pass
            except HttpResponseError as exc:
                raise _wrap(exc, "create_container", self._container_name) from exc
            self._container_ready = True


def _strip_scheme(uri: str) -> str:
    if not uri.startswith(_URI_SCHEME):
        raise ValueError(f"unsupported URI scheme: {uri!r}")
    return uri[len(_URI_SCHEME) :]


def _wrap(exc: HttpResponseError, operation: str, path: str) -> StorageProviderError:
    logger.error(
        "Azure Blob Storage %s failed",
        operation,
        exc_info=exc,
        extra={"provider": "azure_blob", "path": path},
    )
    return StorageProviderError(f"Azure Blob Storage {operation} failed for {path!r}: {exc}")
