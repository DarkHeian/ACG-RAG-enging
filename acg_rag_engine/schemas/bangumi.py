"""Minimal application-facing models for Bangumi-derived data."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SourceMeta(BaseModel):
    source: str = "bangumi"
    source_id: int | str | None = None
    url: str | None = None


class ImageAsset(BaseModel):
    """A locally served cached image, with its upstream URL retained for refreshes."""

    asset_id: str
    url: str
    source_url: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    reason: str = "unknown"


class SubjectSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int
    name: str
    name_cn: str | None = None
    summary: str | None = None
    type: int | str | None = None
    score: float | None = None
    rank: int | None = None
    tags: list[str] = Field(default_factory=list)
    image: ImageAsset | None = None
    source: SourceMeta = Field(default_factory=SourceMeta)


class CharacterSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int
    name: str
    name_cn: str | None = None
    summary: str | None = None
    type: int | str | None = None
    tags: list[str] = Field(default_factory=list)
    image: ImageAsset | None = None
    source: SourceMeta = Field(default_factory=SourceMeta)


class PersonSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int
    name: str
    name_cn: str | None = None
    summary: str | None = None
    type: int | str | None = None
    tags: list[str] = Field(default_factory=list)
    source: SourceMeta = Field(default_factory=SourceMeta)


class SearchResult(BaseModel):
    items: list[SubjectSummary]
    total: int | None = None
    source: SourceMeta = Field(default_factory=SourceMeta)


class CharacterSearchResult(BaseModel):
    items: list[CharacterSummary]
    total: int | None = None
    source: SourceMeta = Field(default_factory=SourceMeta)


def tag_names(raw_tags: Any) -> list[str]:
    """Accept Bangumi's tag objects while keeping the app model intentionally small."""
    if not isinstance(raw_tags, list):
        return []
    return [tag["name"] if isinstance(tag, dict) and "name" in tag else str(tag) for tag in raw_tags]
