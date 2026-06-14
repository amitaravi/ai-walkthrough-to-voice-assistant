import asyncio
import logging
from abc import ABC, abstractmethod
from pathlib import Path

import aiofiles

from config import settings

logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    @abstractmethod
    async def save(self, data: bytes, key: str) -> str:
        """Persist data under key; return the key."""
        ...

    @abstractmethod
    async def get_url(self, key: str, expiry_seconds: int = 3600) -> str:
        """Return a URL to access the stored file."""
        ...

    @abstractmethod
    async def get_local_path(self, key: str) -> str:
        """Return a local filesystem path for the given key.

        LocalStorage returns the existing on-disk path.
        R2Storage downloads to a temp path and returns that.
        """
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete the stored file."""
        ...


class LocalStorage(StorageBackend):
    def __init__(self, base_path: str | None = None) -> None:
        self._base = Path(base_path or settings.LOCAL_STORAGE_PATH)

    async def save(self, data: bytes, key: str) -> str:
        dest = self._base / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(dest, "wb") as f:
            await f.write(data)
        logger.info("LocalStorage saved: %s (%d bytes)", key, len(data))
        return key

    async def get_url(self, key: str, expiry_seconds: int = 3600) -> str:
        base_url = settings.LOCAL_STORAGE_URL.rstrip("/")
        if base_url:
            return f"{base_url}/{key}"
        return (self._base / key).as_uri()  # fallback: file:// (dev only)

    async def get_local_path(self, key: str) -> str:
        return str(self._base / key)

    async def delete(self, key: str) -> None:
        path = self._base / key
        if path.exists():
            path.unlink()
            logger.info("LocalStorage deleted: %s", key)


class R2Storage(StorageBackend):
    """Cloudflare R2 storage via the S3-compatible API (boto3)."""

    def __init__(self) -> None:
        import boto3  # local import — only needed when STORAGE_BACKEND=r2

        endpoint = f"https://{settings.CF_ACCOUNT_ID}.r2.cloudflarestorage.com"
        self._bucket = settings.CF_R2_BUCKET
        self._public_url = settings.CF_R2_PUBLIC_URL.rstrip("/")
        self._s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=settings.CF_R2_ACCESS_KEY,
            aws_secret_access_key=settings.CF_R2_SECRET_KEY,
            region_name="auto",
        )

    async def save(self, data: bytes, key: str) -> str:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._s3.put_object(Bucket=self._bucket, Key=key, Body=data),
        )
        logger.info("R2Storage saved: %s (%d bytes)", key, len(data))
        return key

    async def get_url(self, key: str, expiry_seconds: int = 3600) -> str:
        # Audio files under audio/ prefix use the public CDN URL (no signing needed).
        # Everything else gets a pre-signed URL.
        if key.startswith("audio/") and self._public_url:
            return f"{self._public_url}/{key}"
        loop = asyncio.get_running_loop()
        url: str = await loop.run_in_executor(
            None,
            lambda: self._s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expiry_seconds,
            ),
        )
        return url

    async def get_local_path(self, key: str) -> str:
        """Download from R2 to /tmp/vaakya/r2_cache/<key> and return the path."""
        dest = Path("/tmp/vaakya/r2_cache") / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(
                None,
                lambda: self._s3.download_file(self._bucket, key, str(dest)),
            )
            logger.info("R2Storage downloaded to local cache: %s", key)
        return str(dest)

    async def delete(self, key: str) -> None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._s3.delete_object(Bucket=self._bucket, Key=key),
        )
        logger.info("R2Storage deleted: %s", key)


def _make_storage() -> StorageBackend:
    if settings.STORAGE_BACKEND.lower() == "r2":
        return R2Storage()
    return LocalStorage()


storage: StorageBackend = _make_storage()
