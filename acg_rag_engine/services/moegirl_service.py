"""Application-level use cases for exact Moegirl Wiki page lookups."""

from urllib.parse import quote

from acg_rag_engine.clients import MoeGirlClient, MoeGirlPage
from acg_rag_engine.schemas.bangumi import CharacterSearchResult, CharacterSummary, SearchResult, SourceMeta, SubjectSummary

from .image_cache import ImageCache


class MoeGirlService:
    """Convert exact Moegirl pages into the engine's existing summary models."""

    def __init__(
        self,
        client: MoeGirlClient | None = None,
        image_cache: ImageCache | None = None,
    ) -> None:
        self.client = client or MoeGirlClient()
        self.image_cache = image_cache or ImageCache()

    async def search_subjects(
        self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
    ) -> SearchResult:
        page = await self._get_content_page(keyword)
        if page is None:
            return SearchResult(items=[], total=0, source=SourceMeta(source="moegirl"))
        return SearchResult(
            items=[await self._to_subject(page, context_tags or [])][:limit],
            total=1,
            source=SourceMeta(source="moegirl"),
        )

    async def search_characters(
        self, character_name: str, work_name: str | None = None, limit: int = 5
    ) -> CharacterSearchResult:
        page = await self._get_character_page(character_name, work_name)
        if page is None:
            return CharacterSearchResult(items=[], total=0, source=SourceMeta(source="moegirl"))
        return CharacterSearchResult(
            items=[await self._to_character(page)][:limit],
            total=1,
            source=SourceMeta(source="moegirl"),
        )

    async def _get_content_page(self, title: str) -> MoeGirlPage | None:
        page = await self.client.get_page(title)
        if page is None or page.is_disambiguation or not page.extract:
            return None
        return page

    async def _get_character_page(self, character_name: str, work_name: str | None) -> MoeGirlPage | None:
        titles = [character_name]
        if work_name:
            titles.extend(
                [
                    f"{character_name}（{work_name}）",
                    f"{character_name}({work_name})",
                ]
            )
        seen: set[str] = set()
        for title in titles:
            if title in seen:
                continue
            seen.add(title)
            page = await self._get_content_page(title)
            if page is not None:
                return page
        return None

    async def _to_subject(self, page: MoeGirlPage, context_tags: list[str]) -> SubjectSummary:
        subject = SubjectSummary(
            id=page.page_id,
            name=page.title,
            name_cn=page.title,
            summary=page.extract,
            type="moegirl_page",
            tags=["萌娘百科", *[str(tag) for tag in context_tags if tag]],
            source=self._source(page),
        )
        if page.image_url:
            subject.image = await self.image_cache.ensure(f"moegirl-subject-{page.page_id}", page.image_url)
        return subject

    async def _to_character(self, page: MoeGirlPage) -> CharacterSummary:
        character = CharacterSummary(
            id=page.page_id,
            name=page.title,
            name_cn=page.title,
            summary=page.extract,
            type="moegirl_page",
            tags=["萌娘百科", "角色"],
            source=self._source(page),
        )
        if page.image_url:
            character.image = await self.image_cache.ensure(f"moegirl-character-page-{page.page_id}", page.image_url)
        return character

    @staticmethod
    def _source(page: MoeGirlPage) -> SourceMeta:
        url = page.page_url or f"https://zh.moegirl.org.cn/{quote(page.title)}"
        return SourceMeta(source="moegirl", source_id=page.page_id, url=url)
