"""Minimal end-to-end natural-language query engine returning evidence, never final prose."""

from typing import Protocol

from acg_rag_engine.config import get_settings
from acg_rag_engine.planner import DeepSeekPlannerClient, MimoPlannerClient, PlannerRouter
from acg_rag_engine.planner.clients import PlannerConfigurationError
from acg_rag_engine.schemas import EvidenceItem, EvidencePacket, QueryRequest

from .subject_service import SubjectService


class QueryPlanner(Protocol):
    async def create_plan(self, user_text: str, enabled_tools: list[str]): ...


class QueryEngine:
    """Planner integration is optional; safe raw-keyword subject search is the current fallback."""

    def __init__(self, subject_service: SubjectService | None = None, planner: QueryPlanner | None = None) -> None:
        self.subject_service = subject_service or SubjectService()
        settings = get_settings()
        self.planner = planner or PlannerRouter(
            [MimoPlannerClient(settings), DeepSeekPlannerClient(settings)], settings.planner_max_retries
        )

    async def execute(self, request: QueryRequest) -> EvidencePacket:
        warnings: list[str] = []
        keyword = request.raw_query
        try:
            plan = await self.planner.create_plan(request.raw_query, ["lookup_subject_dossier"])
            if not plan.is_acg_query:
                return EvidencePacket(request_id=request.request_id, status="not_acg")
            for action in plan.actions:
                if action.tool == "lookup_subject_dossier":
                    keyword = str(action.arguments.get("name") or action.arguments.get("query") or keyword)
                    break
        except PlannerConfigurationError:
            warnings.append("planner_fallback")
        except Exception:
            warnings.append("planner_unavailable")

        result = await self.subject_service.search_subjects(keyword, limit=5)
        if not result.items:
            return EvidencePacket(request_id=request.request_id, status="not_found", warnings=warnings)

        evidence = [
            EvidenceItem(
                kind="subject_candidate",
                title=item.name_cn or item.name,
                facts={"id": item.id, "name": item.name, "name_cn": item.name_cn, "type": item.type, "score": item.score, "rank": item.rank, "tags": item.tags},
                content_excerpt=item.summary[:2000] if item.summary else None,
                is_truncated=bool(item.summary and len(item.summary) > 2000),
                untrusted_content=True,
                source=item.source,
            )
            for item in result.items
        ]
        return EvidencePacket(request_id=request.request_id, status="ok", evidence=evidence, warnings=warnings)

    async def aclose(self) -> None:
        """Release clients when an embedded host unloads the adapter."""
        await self.subject_service.client.aclose()
