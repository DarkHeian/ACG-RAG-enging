"""Small async client for the subset of Bangumi OpenAPI used by this project."""

from typing import Any

import httpx

from acg_rag_engine.config import Settings, get_settings


class BangumiClient:
    """HTTP boundary only; response transformation belongs in service modules."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        headers = {"Accept": "application/json"}
        if self.settings.bangumi_access_token:
            headers["Authorization"] = f"Bearer {self.settings.bangumi_access_token}"
        self._client = httpx.AsyncClient(
            base_url=self.settings.bangumi_base_url,
            headers=headers,
            timeout=httpx.Timeout(15.0),
        )

    def _ensure_token(self) -> None:
        if not self.settings.bangumi_access_token:
            raise RuntimeError("BANGUMI_ACCESS_TOKEN is missing. Add it to the project's .env file.")

    async def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        self._ensure_token()
        response = await self._client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()

    async def get_subject(self, subject_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/subjects/{subject_id}")

    async def search_subjects(
        self, keyword: str, type: int | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Search uses the OpenAPI POST endpoint; expand filters only when needed."""
        payload: dict[str, Any] = {"keyword": keyword, "limit": limit}
        if type is not None:
            payload["filter"] = {"type": [type]}
        return await self._request("POST", "/search/subjects", json=payload)

    async def get_character(self, character_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/characters/{character_id}")

    async def search_characters(self, keyword: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search Bangumi characters by name or a name-plus-work query."""
        return await self._request("POST", "/search/characters", json={"keyword": keyword, "limit": limit})

    async def get_person(self, person_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/persons/{person_id}")

    async def get_subject_characters(self, subject_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", f"/subjects/{subject_id}/characters")

    async def get_subject_persons(self, subject_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", f"/subjects/{subject_id}/persons")

    async def aclose(self) -> None:
        await self._client.aclose()
