"""Application-level use cases for Bangumi characters."""

from typing import Any

from acg_rag_engine.clients import BangumiClient
from acg_rag_engine.schemas.bangumi import CharacterSummary, SourceMeta, tag_names


class CharacterService:
    def __init__(self, client: BangumiClient | None = None) -> None:
        self.client = client or BangumiClient()

    async def get_character(self, character_id: int) -> CharacterSummary:
        raw = await self.client.get_character(character_id)
        return self._to_summary(raw)

    @staticmethod
    def _to_summary(raw: dict[str, Any]) -> CharacterSummary:
        return CharacterSummary(
            id=raw["id"],
            name=raw.get("name", ""),
            name_cn=raw.get("name_cn") or None,
            summary=raw.get("summary") or None,
            type=raw.get("type"),
            tags=tag_names(raw.get("tags")),
            source=SourceMeta(source_id=raw["id"], url=f"https://bgm.tv/character/{raw['id']}"),
        )
