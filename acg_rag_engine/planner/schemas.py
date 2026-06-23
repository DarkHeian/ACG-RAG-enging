"""Strict, small schemas for untrusted LLM-produced query plans."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


PlannerTool = Literal[
    "resolve_acg_name",
    "search_subjects",
    "get_subject",
    "get_character",
    "get_person",
    "get_subject_characters",
    "get_subject_persons",
    "web_canonical_name_lookup",
]


class PlannerAction(BaseModel):
    """One allow-listed, read-only lookup action proposed by the planner."""

    model_config = ConfigDict(extra="forbid")

    tool: PlannerTool
    arguments: dict[str, Any] = Field(default_factory=dict)
    reason: str | None = Field(default=None, max_length=300)


class QueryPlan(BaseModel):
    """A stateless plan. The executor must validate arguments before every call."""

    model_config = ConfigDict(extra="forbid")

    actions: list[PlannerAction] = Field(min_length=1, max_length=3)
