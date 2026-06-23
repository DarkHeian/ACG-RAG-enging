"""Minimal end-to-end natural-language query engine returning evidence, never final prose."""

from acg_rag_engine.schemas import EvidenceItem, EvidencePacket, QueryRequest

from .subject_service import SubjectService


class QueryEngine:
    """Planner integration is optional; safe raw-keyword subject search is the current fallback."""

    def __init__(self, subject_service: SubjectService | None = None) -> None:
        self.subject_service = subject_service or SubjectService()

    async def execute(self, request: QueryRequest) -> EvidencePacket:
        # TODO: Ask the dynamic, stateless planner for high-level dossier actions when configured.
        # Until then, the raw message is intentionally treated as an untrusted search keyword.
        result = await self.subject_service.search_subjects(request.raw_query, limit=5)
        if not result.items:
            return EvidencePacket(request_id=request.request_id, status="not_found")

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
        return EvidencePacket(request_id=request.request_id, status="ok", evidence=evidence)
