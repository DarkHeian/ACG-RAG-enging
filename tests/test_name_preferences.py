from datetime import datetime, timedelta, timezone

import pytest

from acg_rag_engine.services.name_preferences import NamePreferenceService
from acg_rag_engine.storage import SQLiteStore


def test_pending_preference_requires_owner_approval_before_default_hit() -> None:
    store = SQLiteStore("sqlite:///:memory:")
    service = NamePreferenceService(store=store)
    candidate = {
        "entity_kind": "character",
        "source_name": "bangumi",
        "source_id": 1001,
        "canonical_name": "Nova",
        "display_name": "诺瓦",
        "work_title": "星之卡比",
    }

    pending = service.create_pending_preference("诺瓦", candidate, requested_by="group-user")

    assert service.resolve_preference("诺瓦", "character") is None
    assert pending.alias_text == "诺瓦"
    assert pending.selected_candidate["source_id"] == 1001

    preference = service.approve_pending_preference(pending.pending_id, approved_by_owner="owner")

    assert preference.alias_text == "诺瓦"
    assert preference.normalized_alias == "诺瓦"
    assert preference.entity_kind == "character"
    assert preference.source_name == "bangumi"
    assert preference.source_id == "1001"
    assert preference.canonical_name == "Nova"
    assert preference.work_title == "星之卡比"
    assert preference.approved_by == "owner"

    hit = service.resolve_preference(" 诺瓦 ", "character")
    assert hit == preference


def test_expired_pending_preference_cannot_be_approved() -> None:
    service = NamePreferenceService(store=SQLiteStore("sqlite:///:memory:"))
    candidate = {
        "entity_kind": "character",
        "source_name": "bangumi",
        "source_id": 1001,
        "canonical_name": "Nova",
    }
    expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    pending = service.create_pending_preference(
        "诺瓦",
        candidate,
        requested_by="group-user",
        expires_at=expires_at,
    )

    with pytest.raises(ValueError, match="expired"):
        service.approve_pending_preference(pending.pending_id, approved_by_owner="owner")

    assert service.resolve_preference("诺瓦", "character") is None
