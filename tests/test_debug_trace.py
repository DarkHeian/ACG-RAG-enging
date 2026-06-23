import json

from acg_rag_engine.core import DebugTracer


def test_debug_tracer_writes_jsonl_only_when_enabled(tmp_path) -> None:
    path = tmp_path / "trace.jsonl"
    DebugTracer(False, str(path)).record("hidden", "request_received", {"raw_query": "secret"})
    assert not path.exists()

    DebugTracer(True, str(path)).record("visible", "request_received", {"raw_query": "test"})
    event = json.loads(path.read_text(encoding="utf-8"))
    assert event["request_id"] == "visible"
    assert event["data"]["raw_query"] == "test"
