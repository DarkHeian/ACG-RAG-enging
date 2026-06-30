"""Application-level use cases for Bangumi characters."""

from typing import Any

from acg_rag_engine.clients import BangumiClient, MoeGirlClient
from acg_rag_engine.schemas.bangumi import CharacterSearchResult, CharacterSummary, SourceMeta, tag_names
from acg_rag_engine.storage import SQLiteStore

from .image_cache import ImageCache
from .image_selector import ImageSelector


class CharacterService:
    def __init__(
        self,
        client: BangumiClient | None = None,
        store: SQLiteStore | None = None,
        image_cache: ImageCache | None = None,
        moegirl_client: MoeGirlClient | None = None,
    ) -> None:
        self.client = client or BangumiClient()
        self.store = store or SQLiteStore()
        self.image_cache = image_cache or ImageCache()
        self.moegirl_client = moegirl_client or MoeGirlClient()

    async def get_character(self, character_id: int, refresh_missing_image: bool = False) -> CharacterSummary:
        cached = self.store.get_character(character_id)
        if cached is not None:
            if cached.image is not None:
                return await self._refresh_image(cached)
            if not refresh_missing_image:
                return cached
        # Cache miss or cached without image (search API may omit images):
        # fetch full detail from Bangumi which always includes images.
        raw = await self.client.get_character(character_id)
        character = await self._to_summary(raw)
        self.store.save_character(character)
        return character

    async def search_characters(self, keyword: str, limit: int = 10, skip_images: bool = False) -> CharacterSearchResult:
        raw = await self.client.search_characters(keyword, limit=limit)
        items: list[dict[str, Any]] = raw.get("data", []) if isinstance(raw, dict) else raw
        total = raw.get("total") if isinstance(raw, dict) else len(items)
        summaries = [await self._to_summary(item, skip_images=skip_images) for item in items]
        for summary in summaries:
            self.store.save_character(summary)
        return CharacterSearchResult(items=summaries, total=total)

    async def _to_summary(self, raw: dict[str, Any], skip_images: bool = False) -> CharacterSummary:
        character = CharacterSummary(
            id=raw["id"],
            name=raw.get("name", ""),
            name_cn=raw.get("name_cn") or None,
            summary=raw.get("summary") or None,
            type=raw.get("type"),
            tags=tag_names(raw.get("tags")),
            source=SourceMeta(source_id=raw["id"], url=f"https://bgm.tv/character/{raw['id']}"),
        )
        if skip_images:
            return character
        source_url = self._image_source(raw)
        if source_url:
            character.image = ImageSelector.bangumi_character(
                await self.image_cache.ensure(ImageCache.asset_id("character", character.id), source_url)
            )
        return character

    async def _refresh_image(self, character: CharacterSummary) -> CharacterSummary:
        if character.image:
            character.image = ImageSelector.bangumi_character(
                await self.image_cache.ensure(character.image.asset_id, character.image.source_url)
            )
        self.store.save_character(character)
        return character

    @staticmethod
    def _image_source(raw: dict[str, Any]) -> str | None:
        images = raw.get("images")
        if not isinstance(images, dict):
            return None
        for size in ("medium", "large", "small", "grid"):
            if isinstance(images.get(size), str):
                return images[size]
        return None
