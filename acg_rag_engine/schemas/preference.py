"""Schemas for owner-confirmed local name preferences."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NamePreference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias_text: str
    normalized_alias: str
    entity_kind: str
    source_name: str
    source_id: str
    canonical_name: str
    display_name: str | None = None
    work_title: str | None = None
    approved_by: str
    created_at: datetime
    updated_at: datetime


class PendingNamePreference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pending_id: str
    alias_text: str
    normalized_alias: str
    entity_kind: str
    selected_candidate: dict[str, Any] = Field(default_factory=dict)
    requested_by: str
    expires_at: datetime
    created_at: datetime
