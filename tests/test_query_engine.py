import asyncio

from acg_rag_engine.schemas import QueryRequest, SearchResult, SourceMeta, SubjectSummary
from acg_rag_engine.services import QueryEngine


class FakeSubjectService:
    async def search_subjects(self, keyword: str, limit: int = 10) -> SearchResult:
        assert keyword == "千恋万花"
        assert limit == 5
        return SearchResult(
            items=[SubjectSummary(id=1, name="Senren * Banka", name_cn="千恋＊万花", summary="test", source=SourceMeta(source_id=1))]
        )


def test_query_engine_returns_structured_evidence() -> None:
    async def run() -> None:
        engine = QueryEngine(subject_service=FakeSubjectService())  # type: ignore[arg-type]
        packet = await engine.execute(QueryRequest(request_id="request-1", raw_query="千恋万花"))
        assert packet.status == "ok"
        assert packet.evidence[0].title == "千恋＊万花"
        assert packet.evidence[0].untrusted_content is True

    asyncio.run(run())
