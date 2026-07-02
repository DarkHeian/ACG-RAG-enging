from fastapi.testclient import TestClient

from acg_rag_engine.api import routes
from acg_rag_engine.main import app
from acg_rag_engine.services.name_preferences import NamePreferenceService
from acg_rag_engine.storage import SQLiteStore


def test_http_preference_pending_and_approval_flow(monkeypatch) -> None:
    service = NamePreferenceService(store=SQLiteStore("sqlite:///:memory:"))
    monkeypatch.setattr(routes, "_preference_service", service)
    monkeypatch.setattr(routes._query_engine, "preference_service", service)

    with TestClient(app) as client:
        pending_response = client.post(
            "/preferences/pending",
            json={
                "alias_text": "诺瓦",
                "selected_candidate": {
                    "entity_kind": "character",
                    "source_name": "bangumi",
                    "source_id": 1001,
                    "canonical_name": "Nova",
                    "display_name": "诺瓦",
                    "work_title": "星之卡比",
                },
                "requested_by": "group-user",
            },
        )
        assert pending_response.status_code == 200
        pending = pending_response.json()
        assert pending["alias_text"] == "诺瓦"
        assert pending["selected_candidate"]["source_id"] == 1001

        approval_response = client.post(
            f"/preferences/pending/{pending['pending_id']}/approve",
            json={"approved_by_owner": "owner"},
        )
        assert approval_response.status_code == 200
        preference = approval_response.json()

    assert preference["alias_text"] == "诺瓦"
    assert preference["entity_kind"] == "character"
    assert preference["source_id"] == "1001"
    assert service.resolve_preference("诺瓦", "character") is not None
