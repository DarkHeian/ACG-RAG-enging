"""Application-level use cases for Bangumi subjects."""

from typing import Any

from acg_rag_engine.clients import BangumiClient
from acg_rag_engine.schemas.bangumi import SearchResult, SourceMeta, SubjectSummary, tag_names
from acg_rag_engine.storage import SQLiteStore

from .image_cache import ImageCache
from .image_selector import ImageSelector


class SubjectService:
    def __init__(
        self,
        client: BangumiClient | None = None,
        store: SQLiteStore | None = None,
        image_cache: ImageCache | None = None,
    ) -> None:
        self.client = client or BangumiClient()
        self.store = store or SQLiteStore()
        self.image_cache = image_cache or ImageCache()

    async def get_subject(self, subject_id: int, refresh_missing_image: bool = False) -> SubjectSummary:
        cached = self.store.get_subject(subject_id)
        if cached is not None:
            if cached.image is not None:
                return await self._refresh_image(cached)
            if not refresh_missing_image:
                return cached
        # Cache miss or cached without image (search API may omit images):
        # fetch full detail from Bangumi which always includes images.
        raw = await self.client.get_subject(subject_id)
        subject = await self._to_summary(raw)
        self.store.save_subject(subject)
        return subject

    async def search_subjects(
        self,
        keyword: str,
        type: int | None = None,
        limit: int = 10,
        save_results: bool = True,
        skip_images: bool = False,
    ) -> SearchResult:
        raw = await self.client.search_subjects(keyword, type=type, limit=limit)
        # The current endpoint returns a list; retain a tolerant branch for future API adapters.
        items: list[dict[str, Any]] = raw.get("data", []) if isinstance(raw, dict) else raw
        total = raw.get("total") if isinstance(raw, dict) else len(items)
        summaries = [await self._to_summary(item, skip_images=skip_images) for item in items]
        if save_results:
            for summary in summaries:
                self.store.save_subject(summary)
        return SearchResult(items=summaries, total=total)

    async def _to_summary(self, raw: dict[str, Any], skip_images: bool = False) -> SubjectSummary:
        rating = raw.get("rating") or {}
        subject = SubjectSummary(
            id=raw["id"],
            name=raw.get("name", ""),
            name_cn=raw.get("name_cn") or None,
            summary=raw.get("summary") or None,
            type=raw.get("type"),
            score=rating.get("score") if isinstance(rating, dict) else None,
            rank=rating.get("rank") if isinstance(rating, dict) else None,
            tags=tag_names(raw.get("tags")),
            source=SourceMeta(source_id=raw["id"], url=f"https://bgm.tv/subject/{raw['id']}"),
        )
        if skip_images:
            return subject
        source_url = self._image_source(raw)
        if source_url:
            subject.image = ImageSelector.bangumi_subject(
                await self.image_cache.ensure(ImageCache.asset_id("subject", subject.id), source_url)
            )
        return subject

    async def _refresh_image(self, subject: SubjectSummary) -> SubjectSummary:
        if subject.image:
            subject.image = ImageSelector.bangumi_subject(
                await self.image_cache.ensure(subject.image.asset_id, subject.image.source_url)
            )
            self.store.save_subject(subject)
        return subject

    @staticmethod
    def _image_source(raw: dict[str, Any]) -> str | None:
        images = raw.get("images")
        if not isinstance(images, dict):
            return None
        for size in ("medium", "common", "large", "small", "grid"):
            if isinstance(images.get(size), str):
                return images[size]
        return None
