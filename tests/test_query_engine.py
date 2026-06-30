import asyncio

from acg_rag_engine.planner import PlannerAction, QueryPlan
from acg_rag_engine.schemas import (
    CharacterSearchResult,
    CharacterSummary,
    ImageAsset,
    QueryRequest,
    SearchResult,
    SourceMeta,
    SubjectSummary,
)
from acg_rag_engine.services import QueryEngine


class FakeSubjectService:
    async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
        assert keyword == "千恋万花"
        assert limit == 5
        return SearchResult(
            items=[SubjectSummary(id=1, name="Senren * Banka", name_cn="千恋＊万花", summary="test", source=SourceMeta(source_id=1))]
        )


class EmptyMoeGirlService:
    async def search_subjects(
        self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
    ) -> SearchResult:
        return SearchResult(items=[], total=0, source=SourceMeta(source="moegirl"))

    async def search_characters(
        self, character_name: str, work_name: str | None = None, limit: int = 5
    ) -> CharacterSearchResult:
        return CharacterSearchResult(items=[], total=0, source=SourceMeta(source="moegirl"))


class DossierPlanner:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        assert "lookup_subject_dossier" in enabled_tools
        return QueryPlan(
            is_acg_query=True,
            actions=[PlannerAction(tool="lookup_subject_dossier", arguments={"name": "千恋万花"})],
        )


def test_query_engine_returns_structured_evidence() -> None:
    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=DossierPlanner(),
        )  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="request-1", raw_query="千恋万花"))
        assert packet.status == "ok"
        assert packet.evidence[0].title == "千恋＊万花"
        assert packet.evidence[0].untrusted_content is True
        assert "image_unavailable" in packet.warnings

    asyncio.run(run())


class FakeCharacterService:
    async def search_characters(self, keyword: str, limit: int = 10, skip_images: bool = False) -> CharacterSearchResult:
        assert keyword == "雪菜"
        assert limit == 5
        return CharacterSearchResult(
            items=[
                CharacterSummary(id=1, name="Setsuna", name_cn="雪菜", source=SourceMeta(source_id=1)),
                CharacterSummary(id=2, name="Setsuna 2", name_cn="雪菜", source=SourceMeta(source_id=2)),
            ]
        )


class CharacterPlanner:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        assert "lookup_character" in enabled_tools
        return QueryPlan(
            is_acg_query=True,
            actions=[PlannerAction(tool="lookup_character", arguments={"name": "雪菜"})],
        )


def test_query_engine_requests_clarification_for_ambiguous_character() -> None:
    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=FakeCharacterService(),  # type: ignore[arg-type]
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=CharacterPlanner(),
        )
        packet = await engine.execute(QueryRequest(request_id="character-request", raw_query="查雪菜"))

        assert packet.status == "needs_clarification"
        assert len(packet.clarification_candidates) == 2
        assert packet.evidence[0].kind == "character_candidate"
        assert "image_low_confidence" in packet.warnings

    asyncio.run(run())


def test_query_engine_uses_moegirl_first_for_galgame_context() -> None:
    class GalPlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="lookup_subject_dossier",
                        arguments={"name": "千恋万花", "context_tags": ["Galgame"]},
                    )
                ],
            )

    class BangumiShouldNotBeCalled:
        async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
            raise AssertionError("Bangumi should be fallback only when Moegirl misses")

    class MoegirlHit(EmptyMoeGirlService):
        async def search_subjects(
            self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
        ) -> SearchResult:
            assert keyword == "千恋万花"
            assert context_tags == ["Galgame"]
            return SearchResult(
                items=[
                    SubjectSummary(
                        id=123,
                        name="千恋＊万花",
                        name_cn="千恋＊万花",
                        summary="萌百简介",
                        source=SourceMeta(source="moegirl", source_id=123),
                    )
                ],
                total=1,
                source=SourceMeta(source="moegirl"),
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=BangumiShouldNotBeCalled(),  # type: ignore[arg-type]
            moegirl_service=MoegirlHit(),  # type: ignore[arg-type]
            planner=GalPlanner(),
        )
        packet = await engine.execute(QueryRequest(request_id="galgame-request", raw_query="千恋万花 这个gal嘛"))

        assert packet.status == "ok"
        assert packet.evidence[0].source.source == "moegirl"

    asyncio.run(run())


def test_query_engine_falls_back_to_moegirl_for_anime_when_bangumi_misses() -> None:
    class AnimePlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="lookup_subject_dossier",
                        arguments={"name": "不存在动画", "context_tags": ["动画"]},
                    )
                ],
            )

    class BangumiMiss:
        async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
            return SearchResult(items=[], total=0)

    class MoegirlFallback(EmptyMoeGirlService):
        async def search_subjects(
            self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
        ) -> SearchResult:
            assert keyword == "不存在动画"
            return SearchResult(
                items=[
                    SubjectSummary(
                        id=456,
                        name="不存在动画",
                        name_cn="不存在动画",
                        summary="萌百动画简介",
                        source=SourceMeta(source="moegirl", source_id=456),
                    )
                ],
                total=1,
                source=SourceMeta(source="moegirl"),
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=BangumiMiss(),  # type: ignore[arg-type]
            moegirl_service=MoegirlFallback(),  # type: ignore[arg-type]
            planner=AnimePlanner(),
        )
        packet = await engine.execute(QueryRequest(request_id="anime-request", raw_query="不存在动画 这个番嘛"))

        assert packet.status == "ok"
        assert packet.evidence[0].source.source == "moegirl"

    asyncio.run(run())


def test_query_engine_uses_moegirl_first_for_character() -> None:
    class BangumiCharacterShouldNotBeCalled:
        async def search_characters(self, keyword: str, limit: int = 10, skip_images: bool = False) -> CharacterSearchResult:
            raise AssertionError("Bangumi character lookup should be fallback only when Moegirl misses")

    class MoegirlCharacterHit(EmptyMoeGirlService):
        async def search_characters(
            self, character_name: str, work_name: str | None = None, limit: int = 5
        ) -> CharacterSearchResult:
            assert character_name == "丛雨"
            assert work_name == "千恋万花"
            return CharacterSearchResult(
                items=[
                    CharacterSummary(
                        id=789,
                        name="丛雨",
                        name_cn="丛雨",
                        summary="萌百角色简介",
                        source=SourceMeta(source="moegirl", source_id=789),
                    )
                ],
                total=1,
                source=SourceMeta(source="moegirl"),
            )

    class CharacterWithWorkPlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[PlannerAction(tool="lookup_character", arguments={"name": "丛雨", "work": "千恋万花"})],
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=BangumiCharacterShouldNotBeCalled(),  # type: ignore[arg-type]
            moegirl_service=MoegirlCharacterHit(),  # type: ignore[arg-type]
            planner=CharacterWithWorkPlanner(),
        )
        packet = await engine.execute(QueryRequest(request_id="character-moegirl", raw_query="千恋万花的丛雨"))

        assert packet.status == "ok"
        assert packet.evidence[0].kind == "character_candidate"
        assert packet.evidence[0].source.source == "moegirl"

    asyncio.run(run())


def test_query_engine_exposes_image_confidence_and_reason() -> None:
    class CharacterWithImageService:
        async def search_characters(self, keyword: str, limit: int = 10, skip_images: bool = False) -> CharacterSearchResult:
            return CharacterSearchResult(
                items=[
                    CharacterSummary(
                        id=9,
                        name="Murasame",
                        image=ImageAsset(
                            asset_id="bangumi-character-9",
                            url="/images/bangumi-character-9",
                            source_url="https://images.example/murasame.jpg",
                            confidence=0.9,
                            reason="bangumi_character_image",
                        ),
                        source=SourceMeta(source_id=9),
                    )
                ]
            )

    class CharacterPlannerWithImage:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[PlannerAction(tool="lookup_character", arguments={"name": "Murasame"})],
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=CharacterWithImageService(),  # type: ignore[arg-type]
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=CharacterPlannerWithImage(),
        )
        packet = await engine.execute(QueryRequest(request_id="character-image", raw_query="Murasame"))

        facts = packet.evidence[0].facts
        assert facts["image_url"] == "/images/bangumi-character-9"
        assert facts["image_confidence"] == 0.9
        assert facts["image_reason"] == "bangumi_character_image"

    asyncio.run(run())
