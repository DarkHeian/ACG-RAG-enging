"""Minimal end-to-end natural-language query engine returning evidence, never final prose."""

from typing import Protocol

from acg_rag_engine.config import get_settings
from acg_rag_engine.clients.mimo_web_search import MimoWebResolution, MimoWebSearchClient
from acg_rag_engine.core import DebugTracer
from acg_rag_engine.planner import DeepSeekPlannerClient, MimoPlannerClient, PlannerRouter
from acg_rag_engine.planner.clients import PlannerConfigurationError
from acg_rag_engine.schemas import EvidenceItem, EvidencePacket, QueryRequest

from .character_service import CharacterService
from .subject_service import SubjectService


class QueryPlanner(Protocol):
    async def create_plan(self, user_text: str, enabled_tools: list[str]): ...


class WebNameResolver(Protocol):
    async def resolve_name(self, raw_query: str) -> MimoWebResolution: ...


class QueryEngine:
    """Planner integration is optional; safe raw-keyword subject search is the current fallback."""

    def __init__(
        self,
        subject_service: SubjectService | None = None,
        character_service: CharacterService | None = None,
        planner: QueryPlanner | None = None,
        web_resolver: WebNameResolver | None = None,
        tracer: DebugTracer | None = None,
    ) -> None:
        self.subject_service = subject_service or SubjectService()
        self.character_service = character_service or CharacterService()
        settings = get_settings()
        self.planner = planner or PlannerRouter(
            [MimoPlannerClient(settings), DeepSeekPlannerClient(settings)], settings.planner_max_retries
        )
        self.web_resolver = web_resolver or MimoWebSearchClient(settings)
        self.tracer = tracer or DebugTracer(settings.debug_trace_enabled, settings.debug_trace_path)

    async def execute(self, request: QueryRequest) -> EvidencePacket:
        self.tracer.record(request.request_id, "request_received", request)
        warnings: list[str] = []
        keyword = request.raw_query
        character_work: str | None = None
        selected_tool = "lookup_subject_dossier"
        try:
            plan = await self.planner.create_plan(
                request.raw_query,
                ["lookup_subject_dossier", "lookup_character", "resolve_acg_name"],
            )
            self.tracer.record(request.request_id, "planner_plan", plan)
            if not plan.is_acg_query:
                packet = EvidencePacket(request_id=request.request_id, status="not_acg")
                self.tracer.record(request.request_id, "response_sent", packet)
                return packet
            for action in plan.actions:
                if action.tool in {"lookup_subject_dossier", "lookup_character", "resolve_acg_name"}:
                    selected_tool = "lookup_subject_dossier" if action.tool == "resolve_acg_name" else action.tool
                    extracted_name = (
                        action.arguments.get("name")
                        or action.arguments.get("query")
                        or action.arguments.get("title")
                    )
                    if isinstance(extracted_name, str) and extracted_name.strip():
                        keyword = extracted_name.strip()
                    else:
                        warnings.append("planner_missing_entity_name")
                    if selected_tool == "lookup_character":
                        work = action.arguments.get("work")
                        character_work = str(work) if work else None
                    if action.tool == "resolve_acg_name":
                        context = (
                            action.arguments.get("context")
                            or action.arguments.get("context_tags")
                            or action.arguments.get("context_tag")
                            or []
                        )
                        context_tags = context if isinstance(context, list) else [context]
                        media_context = "、".join(str(tag) for tag in context_tags if tag) or "ACG作品"
                        web_query = f"{keyword} 指的是哪部{media_context}？请联网查证正式名称并给出候选。"
                        resolution = await self.web_resolver.resolve_name(web_query)
                        self.tracer.record(
                            request.request_id,
                            "mimo_web_search",
                            {"query": web_query, "resolution": resolution.__dict__},
                        )
                        if resolution.canonical_name:
                            keyword = resolution.canonical_name
                        else:
                            warnings.append("mimo_web_search_no_canonical_name")
                    break
        except PlannerConfigurationError:
            warnings.append("planner_fallback")
            self.tracer.record(request.request_id, "planner_fallback", {"reason": "planner_not_configured"})
        except Exception:
            warnings.append("planner_unavailable")
            self.tracer.record(request.request_id, "planner_error", {"reason": "planner_unavailable"})

        if selected_tool == "lookup_character":
            return await self._execute_character_lookup(request, keyword, character_work, warnings)

        result = await self.subject_service.search_subjects(keyword, limit=5)
        self.tracer.record(request.request_id, "bangumi_search", {"keyword": keyword, "result": result})
        if not result.items:
            packet = EvidencePacket(request_id=request.request_id, status="not_found", warnings=warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        if any(item.image is None for item in result.items):
            warnings.append("image_unavailable")
        evidence = [
            EvidenceItem(
                kind="subject_candidate",
                title=item.name_cn or item.name,
                facts={
                    "id": item.id,
                    "name": item.name,
                    "name_cn": item.name_cn,
                    "type": item.type,
                    "score": item.score,
                    "rank": item.rank,
                    "tags": item.tags,
                    "image_url": item.image.url if item.image else None,
                },
                content_excerpt=item.summary[:2000] if item.summary else None,
                is_truncated=bool(item.summary and len(item.summary) > 2000),
                untrusted_content=True,
                source=item.source,
            )
            for item in result.items
        ]
        packet = EvidencePacket(request_id=request.request_id, status="ok", evidence=evidence, warnings=warnings)
        self.tracer.record(request.request_id, "response_sent", packet)
        return packet

    async def _execute_character_lookup(
        self,
        request: QueryRequest,
        character_name: str,
        work_name: str | None,
        warnings: list[str],
    ) -> EvidencePacket:
        keyword = " ".join(part for part in (character_name, work_name) if part)
        result = await self.character_service.search_characters(keyword, limit=5)
        self.tracer.record(request.request_id, "bangumi_character_search", {"keyword": keyword, "result": result})
        if not result.items:
            packet = EvidencePacket(request_id=request.request_id, status="not_found", warnings=warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        if any(item.image is None for item in result.items):
            warnings.append("image_unavailable")
        evidence = [
            EvidenceItem(
                kind="character_candidate",
                title=item.name_cn or item.name,
                facts={
                    "id": item.id,
                    "name": item.name,
                    "name_cn": item.name_cn,
                    "type": item.type,
                    "tags": item.tags,
                    "image_url": item.image.url if item.image else None,
                },
                content_excerpt=item.summary[:2000] if item.summary else None,
                is_truncated=bool(item.summary and len(item.summary) > 2000),
                untrusted_content=True,
                source=item.source,
            )
            for item in result.items
        ]
        ambiguous = len(result.items) > 1 and not work_name
        packet = EvidencePacket(
            request_id=request.request_id,
            status="needs_clarification" if ambiguous else "ok",
            evidence=evidence,
            warnings=warnings,
            clarification_candidates=[
                {
                    "id": item.id,
                    "name": item.name,
                    "name_cn": item.name_cn,
                    "image_url": item.image.url if item.image else None,
                }
                for item in result.items
            ]
            if ambiguous
            else [],
        )
        self.tracer.record(request.request_id, "response_sent", packet)
        return packet

    async def aclose(self) -> None:
        """Release clients when an embedded host unloads the adapter."""
        await self.subject_service.client.aclose()
        await self.character_service.client.aclose()
        await self.character_service.moegirl_client.aclose()
        await self.subject_service.image_cache.aclose()
        if self.character_service.image_cache is not self.subject_service.image_cache:
            await self.character_service.image_cache.aclose()
