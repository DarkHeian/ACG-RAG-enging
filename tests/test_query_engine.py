import asyncio

from acg_rag_engine.planner import PlannerAction, QueryPlan
from acg_rag_engine.schemas import CharacterSearchResult, CharacterSummary, QueryRequest, SearchResult, SourceMeta, SubjectSummary
from acg_rag_engine.services import QueryEngine


class FakeSubjectService:
    async def search_subjects(self, keyword: str, limit: int = 10) -> SearchResult:
        assert keyword == "千恋万花"
        assert limit == 5
        return SearchResult(
            items=[SubjectSummary(id=1, name="Senren * Banka", name_cn="千恋＊万花", summary="test", source=SourceMeta(source_id=1))]
        )


class DossierPlanner:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        assert "lookup_subject_dossier" in enabled_tools
        return QueryPlan(
            is_acg_query=True,
            actions=[PlannerAction(tool="lookup_subject_dossier", arguments={"name": "千恋万花"})],
        )


def test_query_engine_returns_structured_evidence() -> None:
    async def run() -> None:
        engine = QueryEngine(subject_service=FakeSubjectService(), planner=DossierPlanner())  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="request-1", raw_query="千恋万花"))
        assert packet.status == "ok"
        assert packet.evidence[0].title == "千恋＊万花"
        assert packet.evidence[0].untrusted_content is True
        assert "image_unavailable" in packet.warnings

    asyncio.run(run())


class FakeCharacterService:
    async def search_characters(self, keyword: str, limit: int = 10) -> CharacterSearchResult:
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
            planner=CharacterPlanner(),
        )
        packet = await engine.execute(QueryRequest(request_id="character-request", raw_query="查雪菜"))

        assert packet.status == "needs_clarification"
        assert len(packet.clarification_candidates) == 2
        assert packet.evidence[0].kind == "character_candidate"

    asyncio.run(run())
