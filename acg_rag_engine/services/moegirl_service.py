"""Application-level use cases for verified Moegirl Wiki page lookups."""

from dataclasses import dataclass
from urllib.parse import quote

from acg_rag_engine.clients import MoeGirlClient, MoeGirlPage
from acg_rag_engine.schemas.bangumi import CharacterSearchResult, CharacterSummary, SearchResult, SourceMeta, SubjectSummary

from .image_cache import ImageCache
from .image_selector import ImageSelector


@dataclass(slots=True)
class _CharacterPageMatch:
    page: MoeGirlPage
    exact_title: bool


class MoeGirlService:
    """Convert verified Moegirl pages into the engine's existing summary models."""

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
        match = await self._get_character_page(character_name, work_name)
        if match is None:
            return CharacterSearchResult(items=[], total=0, source=SourceMeta(source="moegirl"))
        return CharacterSearchResult(
            items=[await self._to_character(match)][:limit],
            total=1,
            source=SourceMeta(source="moegirl"),
        )

    async def _get_content_page(self, title: str) -> MoeGirlPage | None:
        page = await self.client.get_page(title)
        if page is None or page.is_disambiguation or not page.extract:
            return None
        return page

    async def _get_character_page(self, character_name: str, work_name: str | None) -> _CharacterPageMatch | None:
        if not work_name:
            return None

        titles = [
            f"{work_name}/{character_name}",
            f"{character_name}({work_name})",
            f"{character_name}（{work_name}）",
            f"{work_name}:{character_name}",
            character_name,
        ]
        seen: set[str] = set()
        for title in titles:
            if title in seen:
                continue
            seen.add(title)
            page = await self._get_content_page(title)
            if page is not None and self._verified_character_page(page, character_name, work_name):
                return _CharacterPageMatch(page=page, exact_title=True)

        for query in (f"{work_name} {character_name}", f"{character_name} {work_name}"):
            for title in await self.client.search_pages(query, limit=5):
                if title in seen:
                    continue
                seen.add(title)
                page = await self._get_content_page(title)
                if page is not None and self._verified_character_page(page, character_name, work_name):
                    return _CharacterPageMatch(page=page, exact_title=False)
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
            subject.image = ImageSelector.moegirl_subject(
                await self.image_cache.ensure(f"moegirl-subject-{page.page_id}", page.image_url)
            )
        return subject

    async def _to_character(self, match: _CharacterPageMatch) -> CharacterSummary:
        page = match.page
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
            character.image = ImageSelector.moegirl_character_verified(
                await self.image_cache.ensure(f"moegirl-character-page-{page.page_id}", page.image_url),
                exact_title=match.exact_title,
            )
        return character

    @staticmethod
    def _source(page: MoeGirlPage) -> SourceMeta:
        url = page.page_url or f"https://zh.moegirl.org.cn/{quote(page.title)}"
        return SourceMeta(source="moegirl", source_id=page.page_id, url=url)

    @classmethod
    def _verified_character_page(cls, page: MoeGirlPage, character_name: str, work_name: str) -> bool:
        if page.is_disambiguation or not page.extract:
            return False
        if cls._looks_like_non_character_page(page.title):
            return False
        text = " ".join(
            part for part in (page.title, page.redirected_from, page.extract) if isinstance(part, str)
        )
        return cls._contains(text, character_name) and cls._contains(text, work_name)

    @staticmethod
    def _looks_like_non_character_page(title: str) -> bool:
        lowered = title.casefold()
        rejected = ("消歧义", "列表", "角色列表", "登场人物", "category:", "分类:")
        return any(marker in lowered for marker in rejected)

    @classmethod
    def _contains(cls, text: str, needle: str) -> bool:
        text_key = cls._title_key(text)
        needle_key = cls._title_key(needle)
        return bool(needle_key) and needle_key in text_key

    @staticmethod
    def _title_key(value: str) -> str:
        return "".join(ch.casefold() for ch in value if ch.isalnum())
