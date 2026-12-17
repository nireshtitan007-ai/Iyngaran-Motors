import hashlib
import hmac
import time
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError, AuthenticationError


class StorageBackend(Protocol):
    async def create_signed_upload_url(self, object_path: str, content_type: str) -> str: ...
    async def create_signed_read_url(self, object_path: str, expires_in: int = 300) -> str: ...
    async def save_bytes_direct(self, object_path: str, data: bytes, content_type: str) -> None: ...
    async def delete_object(self, object_path: str) -> None: ...


class SupabasePrivateStorage:
    """Private Supabase Storage bucket client using service-role signed URLs."""

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.supabase_url.rstrip("/")
        self.service_key = settings.supabase_service_role_key
        self.bucket = settings.supabase_storage_bucket

    async def create_signed_upload_url(self, object_path: str, content_type: str) -> str:
        url = f"{self.base_url}/storage/v1/object/upload/sign/{self.bucket}/{object_path}"
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(url, headers=headers, json={"upsert": True})
            if res.status_code >= 400:
                raise AppError("Failed to generate private storage upload URL", status_code=502)
            data = res.json()
            signed = data.get("url") or data.get("signedURL")
            if signed and signed.startswith("/"):
                return f"{self.base_url}/storage/v1{signed}"
            return str(signed)

    async def create_signed_read_url(self, object_path: str, expires_in: int = 300) -> str:
        url = f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{object_path}"
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(url, headers=headers, json={"expiresIn": expires_in})
            if res.status_code >= 400:
                raise AppError("Failed to generate private storage read URL", status_code=502)
            data = res.json()
            signed = data.get("signedURL") or data.get("signedUrl")
            if signed and signed.startswith("/"):
                return f"{self.base_url}/storage/v1{signed}"
            return str(signed)

    async def save_bytes_direct(self, object_path: str, data: bytes, content_type: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}"
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            res = await client.post(url, headers=headers, content=data)
            if res.status_code >= 400:
                raise AppError("Failed to upload file to private storage", status_code=502)

    async def delete_object(self, object_path: str) -> None:
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{object_path}"
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            await client.delete(url, headers=headers)


class LocalPrivateStorage:
    """
    Signed private local-disk adapter used in development/test when Supabase credentials
    are not configured. Files are never placed in public static directories and require
    HMAC-verified short-lived tokens to read.
    """

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = root_dir or (Path(__file__).resolve().parents[2] / ".private_storage")
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, object_path: str) -> Path:
        clean = object_path.lstrip("/").replace("..", "")
        target = (self.root_dir / clean).resolve()
        if not str(target).startswith(str(self.root_dir.resolve())):
            raise AppError("Invalid storage object path")
        return target

    @staticmethod
    def sign_token(object_path: str, expires_at: int) -> str:
        secret = get_settings().jwt_access_secret.encode("utf-8")
        msg = f"{object_path}:{expires_at}".encode("utf-8")
        return hmac.new(secret, msg, hashlib.sha256).hexdigest()

    @staticmethod
    def verify_token(object_path: str, expires_at: int, sig: str) -> None:
        if expires_at < int(time.time()):
            raise AuthenticationError("Signed file URL expired", code="signed_url_expired")
        expected = LocalPrivateStorage.sign_token(object_path, expires_at)
        if not hmac.compare_digest(expected, sig):
            raise AuthenticationError("Invalid signed file signature", code="invalid_signature")

    async def create_signed_upload_url(self, object_path: str, content_type: str) -> str:
        exp = int(time.time()) + 300
        sig = self.sign_token(object_path, exp)
        prefix = get_settings().api_v1_prefix
        return f"{prefix}/storage/local-upload?path={object_path}&expires={exp}&sig={sig}"

    async def create_signed_read_url(self, object_path: str, expires_in: int = 300) -> str:
        exp = int(time.time()) + expires_in
        sig = self.sign_token(object_path, exp)
        prefix = get_settings().api_v1_prefix
        return f"{prefix}/storage/local-download?path={object_path}&expires={exp}&sig={sig}"

    async def save_bytes_direct(self, object_path: str, data: bytes, content_type: str) -> None:
        target = self._safe_path(object_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def read_bytes(self, object_path: str) -> bytes:
        target = self._safe_path(object_path)
        if not target.exists():
            raise AppError("Stored object not found", status_code=404, code="not_found")
        return target.read_bytes()

    async def delete_object(self, object_path: str) -> None:
        target = self._safe_path(object_path)
        if target.exists():
            target.unlink()


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.supabase_url and settings.supabase_service_role_key:
        return SupabasePrivateStorage()
    return LocalPrivateStorage()
