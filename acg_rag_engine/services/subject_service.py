"""Application-level use cases for Bangumi subjects."""

from typing import Any

from acg_rag_engine.clients import BangumiClient
from acg_rag_engine.schemas.bangumi import SearchResult, SourceMeta, SubjectSummary, tag_names
from acg_rag_engine.storage import SQLiteStore


class SubjectService:
    def __init__(self, client: BangumiClient | None = None, store: SQLiteStore | None = None) -> None:
        self.client = client or BangumiClient()
        self.store = store or SQLiteStore()

    async def get_subject(self, subject_id: int) -> SubjectSummary:
        cached = self.store.get_subject(subject_id)
        if cached is not None:
            return cached
        raw = await self.client.get_subject(subject_id)
        subject = self._to_summary(raw)
        self.store.save_subject(subject)
        return subject

    async def search_subjects(
        self, keyword: str, type: int | None = None, limit: int = 10
    ) -> SearchResult:
        raw = await self.client.search_subjects(keyword, type=type, limit=limit)
        # The current endpoint returns a list; retain a tolerant branch for future API adapters.
        items: list[dict[str, Any]] = raw.get("data", []) if isinstance(raw, dict) else raw
        total = raw.get("total") if isinstance(raw, dict) else len(items)
        summaries = [self._to_summary(item) for item in items]
        for summary in summaries:
            self.store.save_subject(summary)
        return SearchResult(items=summaries, total=total)

    @staticmethod
    def _to_summary(raw: dict[str, Any]) -> SubjectSummary:
        rating = raw.get("rating") or {}
        return SubjectSummary(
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
