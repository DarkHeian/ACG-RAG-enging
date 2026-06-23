"""Strict, small schemas for untrusted LLM-produced query plans."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


PlannerTool = Literal[
    "lookup_subject_dossier",
    "lookup_character",
    "lookup_person",
    "resolve_acg_name",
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

    is_acg_query: bool
    relevant_text: list[str] = Field(default_factory=list, max_length=3)
    actions: list[PlannerAction] = Field(default_factory=list, max_length=3)
