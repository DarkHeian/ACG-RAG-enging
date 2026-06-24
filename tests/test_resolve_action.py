import asyncio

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


class SubjectServiceSpy:
    async def search_subjects(self, keyword: str, limit: int = 10) -> SearchResult:
        assert keyword == "恋人不行"
        return SearchResult(
            items=[SubjectSummary(id=1, name="resolved", source=SourceMeta(source_id=1))]
        )


class FakeWebResolver:
    async def resolve_name(self, raw_query: str):
        return type("Resolution", (), {"canonical_name": "恋人不行", "__dict__": {"canonical_name": "恋人不行"}})()


def test_resolve_action_uses_name_emitted_by_planner() -> None:
    async def run() -> None:
        engine = QueryEngine(subject_service=SubjectServiceSpy(), planner=ResolvePlanner(), web_resolver=FakeWebResolver())  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="resolve-action", raw_query="你看过 恋人不行 这个番嘛")
        )
        assert packet.status == "ok"

    asyncio.run(run())


def test_lookup_action_accepts_title_emitted_by_planner() -> None:
    class TitlePlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[PlannerAction(tool="lookup_subject_dossier", arguments={"title": "利群与青岛"})],
            )

    class TitleSubjectService(SubjectServiceSpy):
        async def search_subjects(self, keyword: str, limit: int = 10) -> SearchResult:
            assert keyword == "利群与青岛"
            return await super().search_subjects("恋人不行", limit)

    async def run() -> None:
        engine = QueryEngine(subject_service=TitleSubjectService(), planner=TitlePlanner())  # type: ignore[arg-type]
        packet = await engine.execute(
            QueryRequest(request_id="title-action", raw_query="你看过 利群与青岛 这个番嘛")
        )
        assert packet.status == "ok"

    asyncio.run(run())
