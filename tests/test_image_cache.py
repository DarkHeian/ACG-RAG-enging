import asyncio
import os
import time

import httpx

from acg_rag_engine.services import ImageCache


def test_image_cache_downloads_serves_and_expires_images(tmp_path) -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert str(request.url) == "https://images.example/cover.png"
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"png-data")

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        cache = ImageCache(root=tmp_path, client=client)
        image = await cache.ensure("bangumi-subject-1", "https://images.example/cover.png")

        assert image is not None
        assert image.url == "/images/bangumi-subject-1"
        path = cache.get_path(image.asset_id)
        assert path is not None
        assert path.read_bytes() == b"png-data"

        expired_at = time.time() - cache.ttl_seconds - 1
        os.utime(path, (expired_at, expired_at))
        assert await cache.cleanup_expired() == 1
        assert cache.get_path(image.asset_id) is None
        await client.aclose()

    asyncio.run(run())
