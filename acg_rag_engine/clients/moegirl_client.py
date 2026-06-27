"""Read-only MediaWiki client for Moegirl Wiki pages."""

from dataclasses import dataclass

from typing import Any

import httpx

from acg_rag_engine.config import Settings, get_settings


@dataclass(slots=True)
class MoeGirlPage:
    page_id: int
    title: str
    extract: str | None = None
    page_url: str | None = None
    image_url: str | None = None
    redirected_from: str | None = None
    is_disambiguation: bool = False


class MoeGirlClient:
    """Fetch exact MediaWiki pages; all title matching remains in the service layer."""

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

    async def get_page(self, title: str) -> MoeGirlPage | None:
        """Return an exact title/redirect page with plain-text extract, or None if missing."""
        try:
            response = await self._client.get(
                self.api_url,
                params={
                    "action": "query",
                    "titles": title,
                    "redirects": "1",
                    "prop": "extracts|pageimages|info|pageprops",
                    "explaintext": "1",
                    "exsectionformat": "plain",
                    "exchars": "4000",
                    "piprop": "original",
                    "inprop": "url",
                    "format": "json",
                    "formatversion": "2",
                },
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            query = payload.get("query", {})
            pages = query.get("pages", {}) if isinstance(query, dict) else {}
            if not isinstance(pages, list) or not pages:
                return None
            page = pages[0]
            if not isinstance(page, dict) or "missing" in page or "invalid" in page:
                return None
            page_id = page.get("pageid")
            page_title = page.get("title")
            if not isinstance(page_id, int) or not isinstance(page_title, str):
                return None

            redirects = query.get("redirects", []) if isinstance(query, dict) else []
            redirected_from = None
            if isinstance(redirects, list) and redirects:
                first_redirect = redirects[0]
                if isinstance(first_redirect, dict):
                    redirected_from = first_redirect.get("from")

            pageprops = page.get("pageprops", {})
            is_disambiguation = (
                isinstance(pageprops, dict) and "disambiguation" in pageprops
            ) or "消歧义" in page_title
            image_url = page.get("original", {}).get("source") if isinstance(page.get("original"), dict) else None
            extract = page.get("extract")
            return MoeGirlPage(
                page_id=page_id,
                title=page_title,
                extract=extract.strip() if isinstance(extract, str) and extract.strip() else None,
                page_url=page.get("fullurl") if isinstance(page.get("fullurl"), str) else None,
                image_url=image_url if isinstance(image_url, str) else None,
                redirected_from=redirected_from if isinstance(redirected_from, str) else None,
                is_disambiguation=is_disambiguation,
            )
        except (httpx.HTTPError, ValueError):
            return None

    async def search_pages(self, keyword: str, limit: int = 5) -> list[str]:
        """Return likely page titles for a MediaWiki search query."""
        try:
            response = await self._client.get(
                self.api_url,
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": keyword,
                    "srlimit": str(limit),
                    "format": "json",
                    "formatversion": "2",
                },
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            query = payload.get("query", {})
            results = query.get("search", []) if isinstance(query, dict) else []
            if not isinstance(results, list):
                return []
            titles: list[str] = []
            for result in results:
                title = result.get("title") if isinstance(result, dict) else None
                if isinstance(title, str) and title:
                    titles.append(title)
            return titles
        except (httpx.HTTPError, ValueError):
            return []

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
