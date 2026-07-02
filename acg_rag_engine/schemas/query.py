"""Contracts for the future QQbot-to-engine query boundary."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .bangumi import SourceMeta


QueryStatus = Literal["ok", "partial", "not_found", "not_acg", "needs_clarification", "error"]


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=128)
    caller_id: str = Field(default="anonymous", min_length=1, max_length=128)
    raw_query: str = Field(min_length=1, max_length=2000)
    force_refresh: bool = False
    clarification_token: str | None = Field(default=None, max_length=2048)


class EvidenceItem(BaseModel):
    kind: str
    title: str
    facts: dict[str, Any] = Field(default_factory=dict)
    content_excerpt: str | None = None
    is_truncated: bool = False
    untrusted_content: bool = False
    source: SourceMeta


class EvidencePacket(BaseModel):
    request_id: str
    status: QueryStatus
    evidence: list[EvidenceItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    clarification_token: str | None = Field(default=None, max_length=2048)
    clarification_candidates: list[dict[str, Any]] = Field(default_factory=list)
    confirmation_source: str | None = None
    entity_kind: str | None = None
    canonical_name: str | None = None
    work_title: str | None = None
    pixiv_tags: list[str] = Field(default_factory=list)
