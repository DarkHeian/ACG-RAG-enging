"""Opt-in JSONL tracing for short-lived integration debugging."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


class DebugTracer:
    """Write raw request/response flow only when the user explicitly enables tracing."""

    def __init__(self, enabled: bool, path: str) -> None:
        self.enabled = enabled
        self.path = Path(path)

    def record(self, request_id: str, stage: str, data: Any) -> None:
        if not self.enabled:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "stage": stage,
            "data": self._serialize(data),
        }
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    @classmethod
    def _serialize(cls, value: Any) -> Any:
        if hasattr(value, "model_dump"):
            return cls._serialize(value.model_dump(mode="json"))
        if isinstance(value, dict):
            return {str(key): cls._serialize(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._serialize(item) for item in value]
        return value
