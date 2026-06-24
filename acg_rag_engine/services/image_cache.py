"""Private, project-local cache for remote cover and character images."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path
import re
import time
from uuid import uuid4

import httpx

from acg_rag_engine.config import Settings, get_settings
from acg_rag_engine.schemas.bangumi import ImageAsset


PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ASSET_ID = re.compile(r"^[a-z0-9-]+$")
_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}


class ImageCache:
    """Download safe image types once and serve them from a project-relative directory."""

    def __init__(
        self,
        settings: Settings | None = None,
        root: Path | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = settings or get_settings()
        configured_root = Path(settings.image_cache_dir)
        if root is None and configured_root.is_absolute():
            raise ValueError("IMAGE_CACHE_DIR must be a project-relative path.")
        resolved_root = (PROJECT_ROOT / configured_root).resolve()
        if root is None and not resolved_root.is_relative_to(PROJECT_ROOT):
            raise ValueError("IMAGE_CACHE_DIR must stay inside the project directory.")
        self.root = root or resolved_root
        self.ttl_seconds = settings.image_cache_ttl_hours * 60 * 60
        self.max_bytes = 12 * 1024 * 1024
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(20.0), follow_redirects=True)
        self._owns_client = client is None
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _validate_asset_id(asset_id: str) -> None:
        if not _ASSET_ID.fullmatch(asset_id):
            raise ValueError("Invalid image asset id.")

    @staticmethod
    def asset_id(kind: str, source_id: int) -> str:
        return f"bangumi-{kind}-{source_id}"

    def _matches(self, asset_id: str) -> list[Path]:
        if not self.root.exists():
            return []
        return [path for path in self.root.glob(f"{asset_id}.*") if path.is_file() and path.suffix != ".part"]

    def _existing(self, asset_id: str) -> Path | None:
        matches = self._matches(asset_id)
        return matches[0] if matches else None

    def get_path(self, asset_id: str) -> Path | None:
        """Resolve a local image safely and record that it was accessed."""
        self._validate_asset_id(asset_id)
        path = self._existing(asset_id)
        if path:
            os.utime(path, None)
        return path

    async def ensure(self, asset_id: str, source_url: str) -> ImageAsset | None:
        """Return a local image reference, downloading it when the cache is cold."""
        self._validate_asset_id(asset_id)
        if self.get_path(asset_id):
            return ImageAsset(asset_id=asset_id, url=f"/images/{asset_id}", source_url=source_url)

        lock = self._locks.setdefault(asset_id, asyncio.Lock())
        async with lock:
            if self.get_path(asset_id):
                return ImageAsset(asset_id=asset_id, url=f"/images/{asset_id}", source_url=source_url)
            return await self._download(asset_id, source_url)

    async def _download(self, asset_id: str, source_url: str) -> ImageAsset | None:
        temporary: Path | None = None
        try:
            async with self._client.stream("GET", source_url) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                extension = _CONTENT_TYPES.get(content_type)
                content_length = response.headers.get("content-length")
                if extension is None or (content_length and int(content_length) > self.max_bytes):
                    return None

                self.root.mkdir(parents=True, exist_ok=True)
                target = self.root / f"{asset_id}.{extension}"
                temporary = self.root / f".{asset_id}-{uuid4().hex}.part"
                written = 0
                with temporary.open("wb") as output:
                    async for chunk in response.aiter_bytes():
                        written += len(chunk)
                        if written > self.max_bytes:
                            return None
                        output.write(chunk)

            os.replace(temporary, target)
            temporary = None
            for stale in self._matches(asset_id):
                if stale != target:
                    stale.unlink(missing_ok=True)
            return ImageAsset(asset_id=asset_id, url=f"/images/{asset_id}", source_url=source_url)
        except (httpx.HTTPError, OSError, ValueError):
            return None
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    async def cleanup_expired(self) -> int:
        """Delete cache files not accessed inside the configured TTL."""
        if not self.root.exists():
            return 0
        cutoff = time.time() - self.ttl_seconds
        deleted = 0
        for path in self.root.iterdir():
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
                deleted += 1
        return deleted

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


@asynccontextmanager
async def cleanup_loop(cache: ImageCache, interval_hours: int) -> AsyncIterator[None]:
    """Run expiry cleanup at startup and then at the configured interval."""
    await cache.cleanup_expired()
    task = asyncio.create_task(_run_cleanup(cache, interval_hours))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def _run_cleanup(cache: ImageCache, interval_hours: int) -> None:
    while True:
        await asyncio.sleep(interval_hours * 60 * 60)
        await cache.cleanup_expired()
