"""Minimal end-to-end natural-language query engine returning evidence, never final prose."""

from typing import Protocol

from acg_rag_engine.config import get_settings
from acg_rag_engine.clients.mimo_web_search import MimoWebResolution, MimoWebSearchClient
from acg_rag_engine.core import DebugTracer
from acg_rag_engine.planner import DeepSeekPlannerClient, MimoPlannerClient, PlannerRouter
from acg_rag_engine.planner.clients import PlannerConfigurationError
from acg_rag_engine.schemas import (
    CharacterSearchResult,
    EvidenceItem,
    EvidencePacket,
    QueryRequest,
    SearchResult,
    SourceMeta,
)

from .character_service import CharacterService
from .moegirl_service import MoeGirlService
from .name_preferences import NamePreferenceService
from .subject_service import SubjectService


class QueryPlanner(Protocol):
    async def create_plan(self, user_text: str, enabled_tools: list[str]): ...


class WebNameResolver(Protocol):
    async def resolve_name(self, raw_query: str, original_name: str) -> MimoWebResolution: ...


class QueryEngine:
    """Planner integration is optional; safe raw-keyword subject search is the current fallback."""

    def __init__(
        self,
        subject_service: SubjectService | None = None,
        character_service: CharacterService | None = None,
        moegirl_service: MoeGirlService | None = None,
        planner: QueryPlanner | None = None,
        web_resolver: WebNameResolver | None = None,
        preference_service: NamePreferenceService | None = None,
        tracer: DebugTracer | None = None,
    ) -> None:
        self.subject_service = subject_service or SubjectService()
        self.character_service = character_service or CharacterService()
        self.moegirl_service = moegirl_service or MoeGirlService(
            image_cache=getattr(self.subject_service, "image_cache", None)
        )
        settings = get_settings()
        self.planner = planner or PlannerRouter(
            [MimoPlannerClient(settings), DeepSeekPlannerClient(settings)], settings.planner_max_retries
        )
        self.web_resolver = web_resolver or MimoWebSearchClient(settings)
        self.preference_service = preference_service or NamePreferenceService()
        self.tracer = tracer or DebugTracer(settings.debug_trace_enabled, settings.debug_trace_path)

    async def execute(self, request: QueryRequest) -> EvidencePacket:
        self.tracer.record(request.request_id, "request_received", request)
        warnings: list[str] = []
        keyword = request.raw_query
        character_work: str | None = None
        selected_tool = "lookup_subject_dossier"
        subject_context_tags = self._infer_context_tags(request.raw_query)
        resolution_sources: list[dict] = []
        try:
            plan = await self.planner.create_plan(
                request.raw_query,
                ["lookup_subject_dossier", "lookup_character", "resolve_acg_name"],
            )
            self.tracer.record(request.request_id, "planner_plan", plan)
            if not plan.is_acg_query:
                # Planner may misclassify casual phrasing; fall back to keyword search
                # when the raw query contains obvious ACG context words.
                if self._looks_like_acg(request.raw_query):
                    warnings.append("planner_false_not_acg")
                    self.tracer.record(request.request_id, "planner_fallback", {"reason": "false_not_acg"})
                else:
                    packet = EvidencePacket(request_id=request.request_id, status="not_acg")
                    self.tracer.record(request.request_id, "response_sent", packet)
                    return packet
            for action in plan.actions:
                if action.tool not in {"lookup_subject_dossier", "lookup_character", "resolve_acg_name"}:
                    continue
                extracted_name = (
                    action.arguments.get("name")
                    or action.arguments.get("query")
                    or action.arguments.get("title")
                )
                if isinstance(extracted_name, str) and extracted_name.strip():
                    keyword = extracted_name.strip()
                else:
                    warnings.append("planner_missing_entity_name")

                if action.tool == "lookup_character":
                    selected_tool = "lookup_character"
                    character_context = self._context_tags_from_args(action.arguments)
                    work = action.arguments.get("work")
                    character_work = str(work) if work else None
                    if character_context:
                        subject_context_tags = character_context
                    break

                if action.tool == "resolve_acg_name":
                    context = (
                        action.arguments.get("context_tags")
                        or action.arguments.get("context")
                        or action.arguments.get("tags")
                        or action.arguments.get("context_tag")
                        or []
                    )
                    context_tags = context if isinstance(context, list) else [context]
                    subject_context_tags = [str(tag) for tag in context_tags if tag]
                    canonical, sources = await self._resolve_acg_name(
                        request.request_id, keyword, context_tags
                    )
                    resolution_sources = sources
                    if canonical:
                        keyword = canonical
                        selected_tool = "lookup_subject_dossier"
                    else:
                        packet = EvidencePacket(
                            request_id=request.request_id,
                            status="not_found",
                            warnings=warnings + ["name_resolution_failed"],
                        )
                        self.tracer.record(request.request_id, "response_sent", packet)
                        return packet
                    break

                # lookup_subject_dossier
                selected_tool = "lookup_subject_dossier"
                planned_context = self._context_tags_from_args(action.arguments)
                if planned_context:
                    subject_context_tags = planned_context
                break
        except PlannerConfigurationError:
            warnings.append("planner_fallback")
            self.tracer.record(request.request_id, "planner_fallback", {"reason": "planner_not_configured"})
        except Exception as exc:
            warnings.append("planner_unavailable")
            self.tracer.record(
                request.request_id,
                "planner_error",
                {"reason": "planner_unavailable", "error": f"{type(exc).__name__}: {exc}"},
            )
            # Planner failed; if raw_query looks like ACG, try resolution without planner
            if self._looks_like_acg(request.raw_query):
                self.tracer.record(request.request_id, "planner_fallback", {"reason": "planner_error_resolve_fallback"})
                canonical, sources = await self._resolve_acg_name(
                    request.request_id, request.raw_query, []
                )
                if canonical:
                    keyword = canonical
                    selected_tool = "lookup_subject_dossier"
                    subject_context_tags = self._infer_context_tags(request.raw_query)
                    resolution_sources = sources
                else:
                    packet = EvidencePacket(
                        request_id=request.request_id,
                        status="not_found",
                        warnings=warnings + ["planner_unavailable", "name_resolution_failed"],
                    )
                    self.tracer.record(request.request_id, "response_sent", packet)
                    return packet

        if selected_tool == "lookup_character":
            return await self._execute_character_lookup(request, keyword, character_work, warnings)

        return await self._execute_subject_lookup(
            request, keyword, subject_context_tags, resolution_sources, warnings
        )

    async def _execute_subject_lookup(
        self,
        request: QueryRequest,
        keyword: str,
        context_tags: list[str],
        resolution_sources: list[dict],
        warnings: list[str],
    ) -> EvidencePacket:
        preference = self.preference_service.resolve_preference(keyword, "subject", context_tags)
        if preference is not None:
            if "manual_preference_hit" not in warnings:
                warnings.append("manual_preference_hit")
            self.tracer.record(
                request.request_id,
                "name_preference_hit",
                {"alias": keyword, "entity_kind": "subject", "source_id": preference.source_id},
            )
            packet = await self._subject_packet_from_preference(request, preference, resolution_sources, warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        if self._is_galgame_context(context_tags):
            moegirl_result = await self.moegirl_service.search_subjects(keyword, context_tags=context_tags, limit=5)
            self.tracer.record(
                request.request_id,
                "moegirl_subject_search",
                {"keyword": keyword, "context_tags": context_tags, "result": moegirl_result},
            )
            if moegirl_result.items:
                if len(moegirl_result.items) > 1:
                    packet = self._build_ambiguous_subject_packet(request, moegirl_result, warnings)
                    self.tracer.record(request.request_id, "response_sent", packet)
                    return packet
                return self._build_subject_packet(request, moegirl_result, resolution_sources, warnings)

        result = await self.subject_service.search_subjects(keyword, limit=5)
        self.tracer.record(request.request_id, "bangumi_search", {"keyword": keyword, "result": result})
        if not result.items:
            if self._should_try_moegirl_subject_fallback(context_tags):
                moegirl_result = await self.moegirl_service.search_subjects(keyword, context_tags=context_tags, limit=5)
                self.tracer.record(
                    request.request_id,
                    "moegirl_subject_fallback",
                    {"keyword": keyword, "context_tags": context_tags, "result": moegirl_result},
                )
                if moegirl_result.items:
                    if len(moegirl_result.items) > 1:
                        packet = self._build_ambiguous_subject_packet(request, moegirl_result, warnings)
                        self.tracer.record(request.request_id, "response_sent", packet)
                        return packet
                    return self._build_subject_packet(request, moegirl_result, resolution_sources, warnings)
            packet = EvidencePacket(request_id=request.request_id, status="not_found", warnings=warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        if len(result.items) > 1:
            packet = self._build_ambiguous_subject_packet(request, result, warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        # Enrich images from individual subject detail (search API may omit images)
        for item in result.items:
            if item.image is None:
                try:
                    detail = await self.subject_service.get_subject(item.id, refresh_missing_image=True)
                    if detail.image:
                        item.image = detail.image
                        self.tracer.record(
                            request.request_id,
                            "image_enriched",
                            {"subject_id": item.id, "image_url": detail.image.url},
                        )
                except Exception:
                    pass

        packet = self._build_subject_packet(request, result, resolution_sources, warnings)
        self.tracer.record(request.request_id, "response_sent", packet)
        return packet

    async def _subject_packet_from_preference(
        self,
        request: QueryRequest,
        preference,
        resolution_sources: list[dict],
        warnings: list[str],
    ) -> EvidencePacket:
        if preference.source_name == "bangumi":
            subject = await self.subject_service.get_subject(int(preference.source_id), refresh_missing_image=True)
            return self._build_subject_packet(
                request,
                SearchResult(items=[subject], total=1),
                resolution_sources,
                warnings,
            )
        result = await self.moegirl_service.search_subjects(
            preference.canonical_name,
            context_tags=[],
            limit=1,
        )
        return self._build_subject_packet(request, result, resolution_sources, warnings)

    def _build_ambiguous_subject_packet(
        self,
        request: QueryRequest,
        result,
        warnings: list[str],
    ) -> EvidencePacket:
        if "ambiguous_name" not in warnings:
            warnings.append("ambiguous_name")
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
                    "image_url": None,
                    "image_confidence": None,
                    "image_reason": None,
                },
                content_excerpt=item.summary[:2000] if item.summary else None,
                is_truncated=bool(item.summary and len(item.summary) > 2000),
                untrusted_content=True,
                source=item.source,
            )
            for item in result.items
        ]
        candidates = [
            {
                "entity_kind": "subject",
                "source_name": item.source.source,
                "source_id": item.source.source_id if item.source.source_id is not None else item.id,
                "canonical_name": item.name,
                "display_name": item.name_cn or item.name,
                "work_title": None,
            }
            for item in result.items
        ]
        return EvidencePacket(
            request_id=request.request_id,
            status="needs_clarification",
            evidence=evidence,
            warnings=warnings,
            clarification_token=self._clarification_token(request.request_id),
            clarification_candidates=candidates,
        )

    def _build_subject_packet(
        self,
        request: QueryRequest,
        result,
        resolution_sources: list[dict],
        warnings: list[str],
    ) -> EvidencePacket:
        try:
            if any(item.image is None for item in result.items) and "image_unavailable" not in warnings:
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
                        "image_confidence": item.image.confidence if item.image else None,
                        "image_reason": item.image.reason if item.image else None,
                    },
                    content_excerpt=item.summary[:2000] if item.summary else None,
                    is_truncated=bool(item.summary and len(item.summary) > 2000),
                    untrusted_content=True,
                    source=item.source,
                )
                for item in result.items
            ]
            if resolution_sources:
                evidence.append(
                    EvidenceItem(
                        kind="resolution_sources",
                        title="联网解析来源",
                        facts={"sources": resolution_sources},
                        untrusted_content=True,
                        source=SourceMeta(source="web_search"),
                    )
                )
            packet = EvidencePacket(request_id=request.request_id, status="ok", evidence=evidence, warnings=warnings)
        except Exception as exc:
            self.tracer.record(
                request.request_id,
                "evidence_build_error",
                {"reason": "failed_to_build_evidence", "error": f"{type(exc).__name__}: {exc}"},
            )
            packet = EvidencePacket(
                request_id=request.request_id,
                status="error",
                warnings=warnings + ["evidence_build_failed"],
            )
        return packet

    async def _resolve_acg_name(
        self,
        request_id: str,
        extracted_name: str,
        context_tags: list[str],
    ) -> tuple[str | None, list[dict]]:
        """Force MiMo web search + Bangumi verification to resolve an ambiguous ACG name.

        Returns (canonical_name, sources). canonical_name is None if resolution failed.
        """
        media_context = self._resolution_media_context(context_tags)
        web_query = f"{extracted_name} 是什么{media_context}？请联网查证正式名称并给出候选。"

        self.tracer.record(
            request_id,
            "web_search_request",
            {"query": web_query, "original_name": extracted_name, "context_tags": context_tags},
        )
        resolution = await self.web_resolver.resolve_name(web_query, original_name=extracted_name)
        sources = [
            {"title": s.title, "url": s.url}
            for s in resolution.sources
            if s.title or s.url
        ]
        self.tracer.record(
            request_id,
            "web_search_result",
            {
                "original_name": resolution.original_name,
                "canonical_name": resolution.canonical_name,
                "candidates": resolution.candidates,
                "sources": sources,
            },
        )

        candidates_to_verify: list[str] = []
        if resolution.canonical_name:
            candidates_to_verify.append(resolution.canonical_name)
        for c in resolution.candidates:
            if c not in candidates_to_verify:
                candidates_to_verify.append(c)

        if not candidates_to_verify:
            self.tracer.record(request_id, "name_resolution_failed", {"reason": "no_candidates"})
            return None, sources

        for candidate in candidates_to_verify[:4]:
            if self._is_galgame_context(context_tags):
                if await self._verify_moegirl_candidate(request_id, candidate, context_tags):
                    self.tracer.record(
                        request_id,
                        "name_resolution_verified",
                        {"original_name": extracted_name, "canonical_name": candidate, "source": "moegirl"},
                    )
                    return candidate, sources

            try:
                result = await self.subject_service.search_subjects(candidate, limit=3, save_results=False, skip_images=True)
            except Exception:
                self.tracer.record(
                    request_id,
                    "bangumi_verification_error",
                    {"candidate": candidate, "reason": "bangumi_api_error"},
                )
                continue
            self.tracer.record(
                request_id,
                "bangumi_verification",
                {
                    "candidate": candidate,
                    "bangumi_matches": [
                        {"id": item.id, "name": item.name, "name_cn": item.name_cn}
                        for item in (result.items or [])[:3]
                    ],
                },
            )
            if self._bangumi_result_matches_candidate(candidate, result):
                self.tracer.record(
                    request_id,
                    "name_resolution_verified",
                    {"original_name": extracted_name, "canonical_name": candidate, "source": "bangumi"},
                )
                return candidate, sources
            if result.items:
                self.tracer.record(
                    request_id,
                    "bangumi_verification_rejected",
                    {"candidate": candidate, "reason": "title_mismatch"},
                )

            if self._should_try_moegirl_subject_fallback(context_tags):
                if await self._verify_moegirl_candidate(request_id, candidate, context_tags):
                    self.tracer.record(
                        request_id,
                        "name_resolution_verified",
                        {"original_name": extracted_name, "canonical_name": candidate, "source": "moegirl"},
                    )
                    return candidate, sources

        self.tracer.record(request_id, "name_resolution_failed", {"reason": "no_verified_match"})
        return None, sources

    async def _verify_moegirl_candidate(
        self, request_id: str, candidate: str, context_tags: list[str]
    ) -> bool:
        try:
            result = await self.moegirl_service.search_subjects(candidate, context_tags=context_tags, limit=1)
        except Exception:
            self.tracer.record(
                request_id,
                "moegirl_verification_error",
                {"candidate": candidate, "reason": "moegirl_api_error"},
            )
            return False
        self.tracer.record(
            request_id,
            "moegirl_verification",
            {
                "candidate": candidate,
                "moegirl_matches": [
                    {"id": item.id, "name": item.name, "name_cn": item.name_cn}
                    for item in (result.items or [])[:1]
                ],
            },
        )
        if self._moegirl_result_matches_candidate(candidate, result):
            return True
        if result.items:
            self.tracer.record(
                request_id,
                "moegirl_verification_rejected",
                {"candidate": candidate, "reason": "title_mismatch"},
            )
        return False

    @classmethod
    def _bangumi_result_matches_candidate(cls, candidate: str, result) -> bool:
        return any(
            cls._same_titleish(candidate, item.name) or cls._same_titleish(candidate, item.name_cn or "")
            for item in (result.items or [])
        )

    @classmethod
    def _moegirl_result_matches_candidate(cls, candidate: str, result) -> bool:
        return any(
            cls._same_titleish(candidate, item.name) or cls._same_titleish(candidate, item.name_cn or "")
            for item in (result.items or [])
        )

    @classmethod
    def _same_titleish(cls, left: str, right: str) -> bool:
        left_key = cls._title_key(left)
        right_key = cls._title_key(right)
        return bool(left_key) and left_key == right_key

    @staticmethod
    def _title_key(value: str) -> str:
        return "".join(ch.casefold() for ch in value if ch.isalnum())

    @staticmethod
    def _resolution_media_context(context_tags: list[str]) -> str:
        normalized = [str(tag).strip() for tag in context_tags if str(tag).strip()]
        lowered = {tag.lower() for tag in normalized}
        if lowered & {"galgame", "gal", "视觉小说", "visual novel", "vn"}:
            return "Galgame"
        if any(tag in {"动画", "番剧", "动漫"} for tag in normalized):
            return "动漫"
        if "漫画" in normalized:
            return "漫画"
        if "轻小说" in normalized:
            return "轻小说"
        if "角色" in normalized:
            return "角色"
        if "游戏" in normalized:
            return "游戏"
        return "ACG作品"

    @staticmethod
    def _context_tags_from_args(arguments: dict) -> list[str]:
        context = (
            arguments.get("context_tags")
            or arguments.get("context")
            or arguments.get("tags")
            or arguments.get("context_tag")
            or []
        )
        tags = context if isinstance(context, list) else [context]
        return [str(tag) for tag in tags if tag]

    @staticmethod
    def _infer_context_tags(text: str) -> list[str]:
        tags: list[str] = []
        lowered = text.lower()
        if any(keyword in lowered for keyword in ("galgame", "gal game", "视觉小说")) or "gal" in lowered:
            tags.append("Galgame")
        if any(keyword in text for keyword in ("动画", "番剧", "动漫", "这个番", "新番")):
            tags.append("动画")
        if "角色" in text:
            tags.append("角色")
        if "漫画" in text:
            tags.append("漫画")
        if "轻小说" in text:
            tags.append("轻小说")
        if "游戏" in text and "Galgame" not in tags:
            tags.append("游戏")
        return tags

    @staticmethod
    def _is_galgame_context(context_tags: list[str]) -> bool:
        return any(str(tag).lower() in {"galgame", "gal", "视觉小说", "visual novel", "vn"} for tag in context_tags)

    @staticmethod
    def _is_anime_context(context_tags: list[str]) -> bool:
        return any(str(tag) in {"动画", "番剧", "动漫"} for tag in context_tags)

    def _should_try_moegirl_subject_fallback(self, context_tags: list[str]) -> bool:
        return self._is_anime_context(context_tags)

    @staticmethod
    def _looks_like_acg(text: str) -> bool:
        """Cheap heuristic: does the text contain ACG context keywords?"""
        keywords = [
            "番", "动漫", "动画", "漫画", "游戏", "Galgame", "galgame",
            "轻小说", "角色", "声优", "新番", "里番", "百合", "后宫",
            "异世界", "视觉小说", "里界",
        ]
        return any(kw in text for kw in keywords)

    async def _execute_character_lookup(
        self,
        request: QueryRequest,
        character_name: str,
        work_name: str | None,
        warnings: list[str],
    ) -> EvidencePacket:
        if work_name is None:
            preference = self.preference_service.resolve_preference(character_name, "character", [])
            if preference is not None:
                if "manual_preference_hit" not in warnings:
                    warnings.append("manual_preference_hit")
                self.tracer.record(
                    request.request_id,
                    "name_preference_hit",
                    {"alias": character_name, "entity_kind": "character", "source_id": preference.source_id},
                )
                packet = await self._character_packet_from_preference(request, preference, warnings)
                self.tracer.record(request.request_id, "response_sent", packet)
                return packet

        moegirl_result = await self.moegirl_service.search_characters(character_name, work_name=work_name, limit=5)
        self.tracer.record(
            request.request_id,
            "moegirl_character_search",
            {"keyword": character_name, "work": work_name, "result": moegirl_result},
        )
        if moegirl_result.items:
            packet = self._build_character_packet(request, moegirl_result, work_name, warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        keyword = " ".join(part for part in (character_name, work_name) if part)
        result = await self.character_service.search_characters(keyword, limit=5, skip_images=True)
        self.tracer.record(request.request_id, "bangumi_character_search", {"keyword": keyword, "result": result})
        if not result.items:
            packet = EvidencePacket(request_id=request.request_id, status="not_found", warnings=warnings)
            self.tracer.record(request.request_id, "response_sent", packet)
            return packet

        ambiguous = len(result.items) > 1 and not work_name
        if ambiguous and "ambiguous_name" not in warnings:
            warnings.append("ambiguous_name")

        # Enrich images from individual character detail (search API may omit images)
        if not ambiguous:
            for item in result.items:
                if item.image is None:
                    try:
                        detail = await self.character_service.get_character(item.id, refresh_missing_image=True)
                        if detail.image:
                            item.image = detail.image
                            self.tracer.record(
                                request.request_id,
                                "image_enriched",
                                {"character_id": item.id, "image_url": detail.image.url},
                            )
                    except Exception:
                        pass

        if any(item.image is None for item in result.items):
            warnings.append("image_unavailable")
            if not work_name and "image_low_confidence" not in warnings:
                warnings.append("image_low_confidence")
        packet = self._build_character_packet(request, result, work_name, warnings)
        self.tracer.record(request.request_id, "response_sent", packet)
        return packet

    async def _character_packet_from_preference(
        self,
        request: QueryRequest,
        preference,
        warnings: list[str],
    ) -> EvidencePacket:
        if preference.source_name == "bangumi":
            character = await self.character_service.get_character(int(preference.source_id), refresh_missing_image=True)
            return self._build_character_packet(
                request,
                CharacterSearchResult(items=[character], total=1),
                preference.work_title,
                warnings,
            )
        result = await self.moegirl_service.search_characters(
            preference.canonical_name,
            work_name=preference.work_title,
            limit=1,
        )
        return self._build_character_packet(request, result, preference.work_title, warnings)

    def _build_character_packet(
        self,
        request: QueryRequest,
        result,
        work_name: str | None,
        warnings: list[str],
    ) -> EvidencePacket:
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
                    "image_confidence": item.image.confidence if item.image else None,
                    "image_reason": item.image.reason if item.image else None,
                },
                content_excerpt=item.summary[:2000] if item.summary else None,
                is_truncated=bool(item.summary and len(item.summary) > 2000),
                untrusted_content=True,
                source=item.source,
            )
            for item in result.items
        ]
        ambiguous = len(result.items) > 1 and not work_name
        if ambiguous and "ambiguous_name" not in warnings:
            warnings.append("ambiguous_name")
        if any(item.image is None for item in result.items) and "image_unavailable" not in warnings:
            warnings.append("image_unavailable")
        packet = EvidencePacket(
            request_id=request.request_id,
            status="needs_clarification" if ambiguous else "ok",
            evidence=evidence,
            warnings=warnings,
            clarification_token=self._clarification_token(request.request_id) if ambiguous else None,
            clarification_candidates=[
                {
                    "entity_kind": "character",
                    "source_name": item.source.source,
                    "source_id": item.source.source_id if item.source.source_id is not None else item.id,
                    "canonical_name": item.name,
                    "display_name": item.name_cn or item.name,
                    "work_title": work_name,
                    "id": item.id,
                    "name": item.name,
                    "name_cn": item.name_cn,
                    "image_url": item.image.url if item.image else None,
                    "image_confidence": item.image.confidence if item.image else None,
                    "image_reason": item.image.reason if item.image else None,
                }
                for item in result.items
            ]
            if ambiguous
            else [],
        )
        return packet

    @staticmethod
    def _clarification_token(request_id: str) -> str:
        return f"clarify:{request_id}"

    async def aclose(self) -> None:
        """Release clients when an embedded host unloads the adapter."""
        await self.subject_service.client.aclose()
        await self.character_service.client.aclose()
        await self.character_service.moegirl_client.aclose()
        await self.moegirl_service.client.aclose()
        await self.subject_service.image_cache.aclose()
        if self.character_service.image_cache is not self.subject_service.image_cache:
            await self.character_service.image_cache.aclose()
        if self.moegirl_service.image_cache is not self.subject_service.image_cache:
            await self.moegirl_service.image_cache.aclose()
