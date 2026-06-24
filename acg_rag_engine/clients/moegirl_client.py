"""Read-only MediaWiki client for a character-image fallback."""

from typing import Any

import httpx

from acg_rag_engine.config import Settings, get_settings


class MoeGirlClient:
    """Fetch only a page's lead image; all title matching remains in the service layer."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        settings = settings or get_settings()
        self.api_url = settings.moegirl_api_url
        self._client = client or httpx.AsyncClient(
            headers={"Accept": "application/json", "User-Agent": "acg-rag-engine/0.1"},
            timeout=httpx.Timeout(15.0),
        )
        self._owns_client = client is None

    async def get_lead_image(self, title: str) -> str | None:
        """Return the original lead-image URL for an exact page title, if one exists."""
        try:
            response = await self._client.get(
                self.api_url,
                params={
                    "action": "query",
                    "titles": title,
                    "prop": "pageimages",
                    "piprop": "original",
                    "format": "json",
                },
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            pages = payload.get("query", {}).get("pages", {})
            if not isinstance(pages, dict):
                return None
            for page in pages.values():
                source = page.get("original", {}).get("source") if isinstance(page, dict) else None
                if isinstance(source, str):
                    return source
        except (httpx.HTTPError, ValueError):
            return None
        return None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
