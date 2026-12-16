import os
from hashlib import sha256
from pathlib import Path
from threading import Lock
from urllib.parse import quote

import httpx

from app.core.config import Settings

_validated_private_buckets: set[tuple[str, str, str]] = set()
_bucket_validation_lock = Lock()


class StorageError(Exception):
    """Private object storage operation failed."""


class PrivateInvoiceStorage:
    provider: str

    def upload(self, object_path: str, content: bytes, content_type: str) -> None:
        raise NotImplementedError

    def download(self, object_path: str) -> bytes:
        raise NotImplementedError

    def delete(self, object_path: str) -> None:
        raise NotImplementedError

    def exists(self, object_path: str) -> bool:
        raise NotImplementedError

    def private_reference(self, object_path: str) -> str:
        return f"{self.provider}:{object_path}"


class LocalInvoiceStorage(PrivateInvoiceStorage):
    provider = "local"

    def __init__(self, root: str):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)

    def _path(self, object_path: str) -> Path:
        candidate = (self.root / object_path).resolve()
        if not candidate.is_relative_to(self.root):
            raise StorageError("Invalid private object reference")
        return candidate

    def upload(self, object_path: str, content: bytes, content_type: str) -> None:
        del content_type
        path = self._path(object_path)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as file:
                file.write(content)
        except FileExistsError as exc:
            raise StorageError("Private object already exists") from exc
        except OSError as exc:
            raise StorageError("Private object could not be stored") from exc

    def download(self, object_path: str) -> bytes:
        try:
            return self._path(object_path).read_bytes()
        except OSError as exc:
            raise StorageError("Private object is unavailable") from exc

    def delete(self, object_path: str) -> None:
        try:
            self._path(object_path).unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError("Private object could not be deleted") from exc

    def exists(self, object_path: str) -> bool:
        return self._path(object_path).is_file()


class SupabaseInvoiceStorage(PrivateInvoiceStorage):
    provider = "supabase"

    def __init__(self, settings: Settings):
        self.url = settings.supabase_url.rstrip("/")
        self.bucket = settings.invoice_storage_bucket
        self.headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
        }
        self._validate_private_bucket()

    def _validate_private_bucket(self) -> None:
        key = (self.url, self.bucket, sha256(self.headers["apikey"].encode()).hexdigest())
        if key in _validated_private_buckets:
            return
        with _bucket_validation_lock:
            if key in _validated_private_buckets:
                return
            try:
                response = httpx.get(
                    f"{self.url}/storage/v1/bucket/{quote(self.bucket, safe='')}",
                    headers=self.headers,
                    timeout=15,
                )
                if response.is_error or response.json().get("public") is not False:
                    raise StorageError("Configured invoice bucket must exist and be private")
            except httpx.HTTPError as exc:
                raise StorageError("Private invoice storage is unavailable") from exc
            except ValueError as exc:
                raise StorageError("Private invoice storage configuration is invalid") from exc
            _validated_private_buckets.add(key)

    def _url(self, object_path: str) -> str:
        encoded = "/".join(quote(part, safe="") for part in object_path.split("/"))
        return f"{self.url}/storage/v1/object/{quote(self.bucket, safe='')}/{encoded}"

    def upload(self, object_path: str, content: bytes, content_type: str) -> None:
        try:
            response = httpx.post(
                self._url(object_path),
                headers={**self.headers, "Content-Type": content_type, "x-upsert": "false"},
                content=content,
                timeout=30,
            )
            if response.is_error:
                raise StorageError("Private object could not be stored")
        except httpx.HTTPError as exc:
            raise StorageError("Private object storage is unavailable") from exc

    def download(self, object_path: str) -> bytes:
        try:
            response = httpx.get(self._url(object_path), headers=self.headers, timeout=30)
            if response.status_code == 404:
                raise StorageError("Private object is unavailable")
            response.raise_for_status()
            return response.content
        except httpx.HTTPError as exc:
            raise StorageError("Private object storage is unavailable") from exc

    def delete(self, object_path: str) -> None:
        try:
            response = httpx.delete(self._url(object_path), headers=self.headers, timeout=30)
            if response.status_code not in (200, 204, 404):
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise StorageError("Private object could not be deleted") from exc

    def exists(self, object_path: str) -> bool:
        try:
            response = httpx.head(self._url(object_path), headers=self.headers, timeout=15)
            if response.status_code == 404:
                return False
            response.raise_for_status()
            return True
        except httpx.HTTPError as exc:
            raise StorageError("Private object storage is unavailable") from exc


def get_invoice_storage(settings: Settings | None = None) -> PrivateInvoiceStorage:
    if settings is None:
        from app.core.config import get_settings

        settings = get_settings()
    if settings.invoice_storage_provider == "supabase":
        return SupabaseInvoiceStorage(settings)
    if settings.app_env.lower() not in {"development", "test"}:
        raise StorageError("Local invoice storage is disabled outside development and tests")
    return LocalInvoiceStorage(settings.invoice_local_storage_dir)
