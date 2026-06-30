import asyncio

from acg_rag_engine.clients.mimo_web_search import MimoWebResolution
from acg_rag_engine.planner import PlannerAction, QueryPlan
from acg_rag_engine.schemas import QueryRequest, SearchResult, SourceMeta, SubjectSummary
from acg_rag_engine.services import QueryEngine


class ResolvePlanner:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        assert "resolve_acg_name" in enabled_tools
        return QueryPlan(
            is_acg_query=True,
            actions=[PlannerAction(tool="resolve_acg_name", arguments={"name": "恋人不行"})],
        )


class ResolvePlannerWithTags:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        return QueryPlan(
            is_acg_query=True,
            actions=[
                PlannerAction(
                    tool="resolve_acg_name",
                    arguments={"name": "利群与青岛", "context_tags": ["番剧"]},
                )
            ],
        )


class SubjectServiceSpy:
    def __init__(self, expected_keyword: str = "恋人不行") -> None:
        self.expected_keyword = expected_keyword

    async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
        assert keyword == self.expected_keyword, f"Expected {self.expected_keyword}, got {keyword}"
        return SearchResult(
            items=[SubjectSummary(id=1, name=keyword, source=SourceMeta(source_id=1))]
        )


class FakeWebResolver:
    def __init__(self, canonical_name: str | None = "恋人不行") -> None:
        self._canonical_name = canonical_name

    async def resolve_name(self, raw_query: str, original_name: str = "") -> MimoWebResolution:
        return MimoWebResolution(
            original_name=original_name,
            canonical_name=self._canonical_name,
            candidates=[self._canonical_name] if self._canonical_name else [],
        )


def test_resolve_action_success() -> None:
    """resolve_acg_name with successful web resolution and Bangumi verification."""
    async def run() -> None:
        engine = QueryEngine(
            subject_service=SubjectServiceSpy("恋人不行"),
            planner=ResolvePlanner(),
            web_resolver=FakeWebResolver("恋人不行"),
        )  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="resolve-ok", raw_query="你看过 恋人不行 这个番嘛")
        )
        assert packet.status == "ok", f"Expected ok, got {packet.status}"

    asyncio.run(run())


def test_resolve_action_not_found() -> None:
    """resolve_acg_name returns not_found when web search yields no candidates."""
    async def run() -> None:
        engine = QueryEngine(
            subject_service=SubjectServiceSpy("unused"),
            planner=ResolvePlanner(),
            web_resolver=FakeWebResolver(None),  # No canonical name
        )  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="resolve-nf", raw_query="你看过 不存在番 这个番嘛")
        )
        assert packet.status == "not_found", f"Expected not_found, got {packet.status}"
        assert "name_resolution_failed" in packet.warnings

    asyncio.run(run())


def test_resolve_action_with_context_tags() -> None:
    """resolve_acg_name extracts context_tags from planner arguments."""
    async def run() -> None:
        engine = QueryEngine(
            subject_service=SubjectServiceSpy("上伊那牡丹"),
            planner=ResolvePlannerWithTags(),
            web_resolver=FakeWebResolver("上伊那牡丹"),
        )  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="resolve-tags", raw_query="你看过 利群与青岛 这个番嘛")
        )
        assert packet.status == "ok", f"Expected ok, got {packet.status}"

    asyncio.run(run())


def test_lookup_action_accepts_title_fallback() -> None:
    """lookup_subject_dossier still accepts title field as fallback."""
    class TitlePlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[PlannerAction(tool="lookup_subject_dossier", arguments={"title": "利群与青岛"})],
            )

    class TitleSubjectService(SubjectServiceSpy):
            async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
                assert keyword == "利群与青岛", f"Expected 利群与青岛, got {keyword}"
                return SearchResult(
                    items=[SubjectSummary(id=1, name=keyword, source=SourceMeta(source_id=1))]
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=TitleSubjectService("利群与青岛"),
            planner=TitlePlanner(),
        )  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="title-action", raw_query="你看过 利群与青岛 这个番嘛")
        )
        assert packet.status == "ok"

    asyncio.run(run())


def test_resolve_action_rejects_unresolved_galgame_nickname_redirect() -> None:
    class GalNicknamePlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="resolve_acg_name",
                        arguments={"name": "蜜雪冰城", "context_tags": ["Galgame"]},
                    )
                ],
            )

    class BangumiMismatch:
        async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
            assert save_results is False
            assert keyword == "蜜雪冰城"
            return SearchResult(
                items=[SubjectSummary(id=432937, name="雪王驾到", source=SourceMeta(source_id=432937))]
            )

    class MoegirlMismatch:
        async def search_subjects(
            self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
        ) -> SearchResult:
            assert keyword == "蜜雪冰城"
            return SearchResult(
                items=[SubjectSummary(id=463339, name="雪王", name_cn="雪王", source=SourceMeta(source="moegirl", source_id=463339))],
                total=1,
                source=SourceMeta(source="moegirl"),
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=BangumiMismatch(),  # type: ignore[arg-type]
            moegirl_service=MoegirlMismatch(),  # type: ignore[arg-type]
            planner=GalNicknamePlanner(),
            web_resolver=FakeWebResolver("蜜雪冰城"),
        )  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="resolve-gal-nickname", raw_query="蜜雪冰城 这个gal嘛"))

        assert packet.status == "not_found"
        assert "name_resolution_failed" in packet.warnings

    asyncio.run(run())


def test_resolve_action_uses_specific_media_context_without_generic_pollution() -> None:
    class MixedTagPlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="resolve_acg_name",
                        arguments={"name": "蜜雪冰城", "context_tags": ["Galgame", "ACG作品"]},
                    )
                ],
            )

    class CapturingResolver:
        def __init__(self) -> None:
            self.raw_query = ""

        async def resolve_name(self, raw_query: str, original_name: str = "") -> MimoWebResolution:
            self.raw_query = raw_query
            return MimoWebResolution(original_name=original_name, canonical_name=None, candidates=[])

    async def run() -> None:
        resolver = CapturingResolver()
        engine = QueryEngine(
            subject_service=SubjectServiceSpy("unused"),
            planner=MixedTagPlanner(),
            web_resolver=resolver,
        )  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="resolve-specific-context", raw_query="蜜雪冰城 这个gal嘛"))

        assert packet.status == "not_found"
        assert resolver.raw_query.startswith("蜜雪冰城 是什么Galgame？")
        assert "ACG作品" not in resolver.raw_query

    asyncio.run(run())


def test_resolve_action_uses_moegirl_verification_for_galgame_context() -> None:
    class GalResolvePlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="resolve_acg_name",
                        arguments={"name": "柚子社那部", "context_tags": ["Galgame"]},
                    )
                ],
            )

    class BangumiShouldNotVerifyFirst:
        async def search_subjects(self, keyword: str, limit: int = 10, save_results: bool = True, skip_images: bool = False) -> SearchResult:
            assert save_results is False
            raise AssertionError("Galgame resolution should verify Moegirl before Bangumi fallback")

    class MoegirlVerifier:
        async def search_subjects(
            self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
        ) -> SearchResult:
            assert keyword == "千恋万花"
            assert context_tags == ["Galgame"]
            return SearchResult(
                items=[SubjectSummary(id=123, name="千恋＊万花", source=SourceMeta(source="moegirl", source_id=123))],
                total=1,
                source=SourceMeta(source="moegirl"),
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=BangumiShouldNotVerifyFirst(),  # type: ignore[arg-type]
            moegirl_service=MoegirlVerifier(),  # type: ignore[arg-type]
            planner=GalResolvePlanner(),
            web_resolver=FakeWebResolver("千恋万花"),
        )  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="resolve-gal", raw_query="柚子社那部 gal"))

        assert packet.status == "ok"
        assert packet.evidence[0].source.source == "moegirl"

    asyncio.run(run())
