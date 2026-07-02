"""Owner-confirmed local defaults for ambiguous ACG names."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from acg_rag_engine.alias import normalize_alias
from acg_rag_engine.schemas import NamePreference, PendingNamePreference
from acg_rag_engine.storage import SQLiteStore


class NamePreferenceService:
    """Manage local alias defaults without depending on any chat platform."""

    def __init__(self, store: SQLiteStore | None = None, pending_ttl_hours: int = 24) -> None:
        self.store = store or SQLiteStore()
        self.pending_ttl_hours = pending_ttl_hours

    def resolve_preference(
        self,
        alias_text: str,
        entity_kind: str,
        context_tags: list[str] | None = None,
    ) -> NamePreference | None:
        _ = context_tags
        normalized = normalize_alias(alias_text)
        if not normalized:
            return None
        return self.store.get_name_preference(normalized, entity_kind)

    def create_pending_preference(
        self,
        alias_text: str,
        selected_candidate: dict[str, Any],
        requested_by: str,
        expires_at: datetime | None = None,
    ) -> PendingNamePreference:
        normalized = normalize_alias(alias_text)
        entity_kind = str(selected_candidate.get("entity_kind") or "").strip()
        if not normalized:
            raise ValueError("alias_text is required")
        if not entity_kind:
            raise ValueError("selected_candidate.entity_kind is required")
        now = datetime.now(timezone.utc)
        pending = PendingNamePreference(
            pending_id=uuid4().hex,
            alias_text=alias_text,
            normalized_alias=normalized,
            entity_kind=entity_kind,
            selected_candidate=selected_candidate,
            requested_by=requested_by,
            expires_at=expires_at or now + timedelta(hours=self.pending_ttl_hours),
            created_at=now,
        )
        self.store.save_pending_name_preference(pending)
        return pending

    def approve_pending_preference(self, pending_id: str, approved_by_owner: str) -> NamePreference:
        pending = self.store.get_pending_name_preference(pending_id)
        if pending is None:
            raise ValueError("pending preference not found")
        if pending.expires_at <= datetime.now(timezone.utc):
            raise ValueError("pending preference expired")

        candidate = pending.selected_candidate
        source_id = candidate.get("source_id")
        canonical_name = str(candidate.get("canonical_name") or candidate.get("display_name") or "").strip()
        source_name = str(candidate.get("source_name") or "").strip()
        if source_id is None:
            raise ValueError("selected_candidate.source_id is required")
        if not source_name:
            raise ValueError("selected_candidate.source_name is required")
        if not canonical_name:
            raise ValueError("selected_candidate.canonical_name is required")

        now = datetime.now(timezone.utc)
        preference = NamePreference(
            alias_text=pending.alias_text,
            normalized_alias=pending.normalized_alias,
            entity_kind=pending.entity_kind,
            source_name=source_name,
            source_id=str(source_id),
            canonical_name=canonical_name,
            display_name=candidate.get("display_name"),
            work_title=candidate.get("work_title"),
            approved_by=approved_by_owner,
            created_at=now,
            updated_at=now,
        )
        self.store.save_name_preference(preference)
        return preference
