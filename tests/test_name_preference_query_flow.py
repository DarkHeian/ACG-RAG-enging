import asyncio

from acg_rag_engine.planner import PlannerAction, QueryPlan
from acg_rag_engine.schemas import (
    CharacterSearchResult,
    CharacterSummary,
    EvidencePacket,
    SearchResult,
    SourceMeta,
    SubjectSummary,
)
from acg_rag_engine.services import QueryEngine
from acg_rag_engine.services.name_preferences import NamePreferenceService
from acg_rag_engine.storage import SQLiteStore
from tests.test_query_engine import EmptyMoeGirlService, FakeSubjectService


class NovaPlanner:
    async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
        return QueryPlan(
            is_acg_query=True,
            actions=[PlannerAction(tool="lookup_character", arguments={"name": "诺瓦"})],
        )


class AmbiguousNovaCharacterService:
    async def get_character(self, character_id: int, refresh_missing_image: bool = False) -> CharacterSummary:
        return CharacterSummary(
            id=character_id,
            name="Nova",
            name_cn="诺瓦",
            summary="owner-confirmed nova",
            source=SourceMeta(source_id=character_id),
        )

    async def search_characters(
        self, keyword: str, limit: int = 10, skip_images: bool = False
    ) -> CharacterSearchResult:
        assert keyword == "诺瓦"
        return CharacterSearchResult(
            items=[
                CharacterSummary(
                    id=1001,
                    name="Noir",
                    name_cn="诺瓦",
                    source=SourceMeta(source_id=1001),
                    work_title="星空列车与白的旅行",
                    pixiv_tags=["星空鉄道とシロの旅", "ノワール"],
                ),
                CharacterSummary(
                    id=2002,
                    name="Nova",
                    name_cn="诺瓦",
                    source=SourceMeta(source_id=2002),
                    work_title="其他作品",
                    pixiv_tags=["Nova"],
                ),
            ]
        )


def test_query_engine_returns_clarification_token_for_ambiguous_character() -> None:
    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=AmbiguousNovaCharacterService(),  # type: ignore[arg-type]
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=NovaPlanner(),
            preference_service=NamePreferenceService(store=SQLiteStore("sqlite:///:memory:")),
        )

        packet = await engine.execute(QueryRequestShim("nova-ambiguous", "查诺瓦"))

        assert packet.status == "needs_clarification"
        assert packet.clarification_token
        assert "ambiguous_name" in packet.warnings
        assert packet.clarification_candidates[0]["entity_kind"] == "character"
        assert packet.clarification_candidates[0]["source_name"] == "bangumi"
        assert packet.clarification_candidates[0]["source_id"] == 1001

    asyncio.run(run())


def test_query_engine_uses_owner_confirmed_character_preference() -> None:
    async def run() -> None:
        preference_service = NamePreferenceService(store=SQLiteStore("sqlite:///:memory:"))
        pending = preference_service.create_pending_preference(
            "诺瓦",
            {
                "entity_kind": "character",
                "source_name": "bangumi",
                "source_id": 1001,
                "canonical_name": "Nova",
                "display_name": "诺瓦",
                "work_title": "星之卡比",
            },
            requested_by="group-user",
        )
        preference_service.approve_pending_preference(pending.pending_id, approved_by_owner="owner")
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=AmbiguousNovaCharacterService(),  # type: ignore[arg-type]
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=NovaPlanner(),
            preference_service=preference_service,
        )

        packet = await engine.execute(QueryRequestShim("nova-preferred", "查诺瓦"))

        assert packet.status == "ok"
        assert packet.evidence[0].facts["id"] == 1001
        assert "manual_preference_hit" in packet.warnings
        assert packet.clarification_candidates == []

    asyncio.run(run())


def test_query_engine_consumes_clarification_token_for_user_confirmed_character() -> None:
    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            character_service=AmbiguousNovaCharacterService(),  # type: ignore[arg-type]
            moegirl_service=EmptyMoeGirlService(),  # type: ignore[arg-type]
            planner=NovaPlanner(),
            preference_service=NamePreferenceService(store=SQLiteStore("sqlite:///:memory:")),
        )
        first_packet = await engine.execute(QueryRequestShim("nova-first", "来点诺瓦的图"))
        assert first_packet.status == "needs_clarification"

        second_packet = await engine.execute(
            QueryRequestShim(
                "nova-second",
                "是星白里面的诺瓦",
                clarification_token=first_packet.clarification_token,
            )
        )

        assert second_packet.status == "ok"
        assert "user_confirmed_disambiguation" in second_packet.warnings
        assert second_packet.confirmation_source == "user"
        assert second_packet.entity_kind == "character"
        assert second_packet.canonical_name == "Noir"
        assert second_packet.work_title == "星空列车与白的旅行"
        assert second_packet.pixiv_tags == ["星空鉄道とシロの旅", "ノワール"]
        assert second_packet.clarification_candidates == []

        assert (
            engine.preference_service.resolve_preference("诺瓦", "character") is None
        ), "user clarification must not persist without owner approval"

    asyncio.run(run())


def test_clarification_token_stays_within_packet_limit_for_verbose_candidates() -> None:
    candidates = [
        {
            "entity_kind": "character",
            "source_name": "bangumi",
            "source_id": index,
            "canonical_name": f"Nova Candidate {index}",
            "display_name": "诺瓦",
            "work_title": f"很长很长的作品标题{index} 星空列车与白的旅行",
            "pixiv_tags": ["星空鉄道とシロの旅", "ノワール", "ノワ"],
            "id": index,
            "name": f"Nova Candidate {index}",
            "name_cn": "诺瓦",
            "image_url": "/images/" + ("very-long-image-asset-id-" * 12) + str(index),
            "image_confidence": 0.8,
            "image_reason": "bangumi_character_image_with_verbose_reason",
        }
        for index in range(10)
    ]

    token = QueryEngine._clarification_token("oversized-token", candidates)

    packet = EvidencePacket(
        request_id="oversized-token",
        status="needs_clarification",
        clarification_token=token,
        clarification_candidates=candidates,
    )
    decoded = QueryEngine._decode_clarification_candidates(packet.clarification_token or "")

    assert len(token) <= 2048
    assert decoded[0]["work_title"] == "很长很长的作品标题0 星空列车与白的旅行"
    assert "image_url" not in decoded[0]


def test_query_engine_requests_clarification_for_multiple_moegirl_subjects() -> None:
    class GalSubjectPlanner:
        async def create_plan(self, user_text: str, enabled_tools: list[str]) -> QueryPlan:
            return QueryPlan(
                is_acg_query=True,
                actions=[
                    PlannerAction(
                        tool="lookup_subject_dossier",
                        arguments={"name": "诺瓦", "context_tags": ["Galgame"]},
                    )
                ],
            )

    class MultiMoegirlSubjectService(EmptyMoeGirlService):
        async def search_subjects(
            self, keyword: str, context_tags: list[str] | None = None, limit: int = 5
        ) -> SearchResult:
            return SearchResult(
                items=[
                    SubjectSummary(id=1, name="Nova A", name_cn="诺瓦A", source=SourceMeta(source="moegirl", source_id=1)),
                    SubjectSummary(id=2, name="Nova B", name_cn="诺瓦B", source=SourceMeta(source="moegirl", source_id=2)),
                ],
                total=2,
                source=SourceMeta(source="moegirl"),
            )

    async def run() -> None:
        engine = QueryEngine(
            subject_service=FakeSubjectService(),  # type: ignore[arg-type]
            moegirl_service=MultiMoegirlSubjectService(),  # type: ignore[arg-type]
            planner=GalSubjectPlanner(),
            preference_service=NamePreferenceService(store=SQLiteStore("sqlite:///:memory:")),
        )

        packet = await engine.execute(QueryRequestShim("nova-subject-ambiguous", "gal 诺瓦"))

        assert packet.status == "needs_clarification"
        assert packet.clarification_token
        assert packet.clarification_candidates[0]["entity_kind"] == "subject"
        assert packet.clarification_candidates[0]["source_name"] == "moegirl"

    asyncio.run(run())


class QueryRequestShim:
    def __init__(self, request_id: str, raw_query: str, clarification_token: str | None = None) -> None:
        from acg_rag_engine.schemas import QueryRequest

        self._request = QueryRequest(
            request_id=request_id,
            raw_query=raw_query,
            clarification_token=clarification_token,
        )

    def __getattr__(self, name: str):
        return getattr(self._request, name)
