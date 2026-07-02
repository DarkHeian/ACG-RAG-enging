"""Thin HTTP routes. Keep platform-specific behavior out of services and clients."""

from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from acg_rag_engine.config import get_settings
from acg_rag_engine.core import RateLimitExceeded, RequestDeduplicator, SlidingWindowRateLimiter
from acg_rag_engine.schemas import EvidencePacket, NamePreference, PendingNamePreference, QueryRequest
from acg_rag_engine.clients import MoeGirlClient
from acg_rag_engine.services import (
    CharacterService,
    ImageCache,
    MoeGirlService,
    NamePreferenceService,
    QueryEngine,
    SubjectService,
)


router = APIRouter()
_image_cache = ImageCache()
_moegirl_client = MoeGirlClient()
_subject_service = SubjectService(image_cache=_image_cache)
_character_service = CharacterService(image_cache=_image_cache, moegirl_client=_moegirl_client)
_moegirl_service = MoeGirlService(client=_moegirl_client, image_cache=_image_cache)
_preference_service = NamePreferenceService()
_query_engine = QueryEngine(
    subject_service=_subject_service,
    character_service=_character_service,
    moegirl_service=_moegirl_service,
    preference_service=_preference_service,
)
_rate_limiter = SlidingWindowRateLimiter(limit=get_settings().query_rate_limit_per_minute)
_request_deduplicator = RequestDeduplicator()


class PendingPreferenceRequest(BaseModel):
    alias_text: str = Field(min_length=1, max_length=200)
    selected_candidate: dict[str, Any] = Field(default_factory=dict)
    requested_by: str = Field(min_length=1, max_length=128)


class ApprovePreferenceRequest(BaseModel):
    approved_by_owner: str = Field(min_length=1, max_length=128)


def _translate_error(error: Exception) -> HTTPException:
    if isinstance(error, ValueError):
        return HTTPException(status_code=400, detail=str(error))
    if isinstance(error, RuntimeError):
        return HTTPException(status_code=503, detail=str(error))
    if isinstance(error, httpx.HTTPStatusError):
        return HTTPException(status_code=error.response.status_code, detail="Bangumi API request failed")
    if isinstance(error, httpx.HTTPError):
        return HTTPException(status_code=502, detail="Bangumi API is unavailable")
    return HTTPException(status_code=500, detail="Unexpected server error")


async def enforce_rate_limit(
    client_id: Annotated[str | None, Header(alias="X-Client-ID")] = None,
) -> None:
    """Callers should send a stable ID; anonymous callers safely share one bucket."""
    try:
        await _rate_limiter.check(client_id or "anonymous")
    except RateLimitExceeded as error:
        raise HTTPException(
            status_code=429,
            detail="Query rate limit exceeded.",
            headers={"Retry-After": str(error.retry_after_seconds)},
        ) from error


def enforce_engine_auth(
    engine_key: Annotated[str | None, Header(alias="X-ACG-Engine-Key")] = None,
) -> None:
    settings = get_settings()
    if settings.engine_auth_required and engine_key != settings.acg_engine_api_key:
        raise HTTPException(status_code=401, detail="Invalid engine API key.")


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/query", response_model=EvidencePacket, dependencies=[Depends(enforce_rate_limit), Depends(enforce_engine_auth)])
async def query(request: QueryRequest) -> EvidencePacket:
    try:
        return await _request_deduplicator.run(request.request_id, lambda: _query_engine.execute(request))
    except Exception as error:
        raise _translate_error(error) from error


@router.post(
    "/preferences/pending",
    response_model=PendingNamePreference,
    dependencies=[Depends(enforce_rate_limit), Depends(enforce_engine_auth)],
)
async def create_pending_preference(request: PendingPreferenceRequest) -> PendingNamePreference:
    try:
        return _preference_service.create_pending_preference(
            request.alias_text,
            request.selected_candidate,
            requested_by=request.requested_by,
        )
    except Exception as error:
        raise _translate_error(error) from error


@router.post(
    "/preferences/pending/{pending_id}/approve",
    response_model=NamePreference,
    dependencies=[Depends(enforce_rate_limit), Depends(enforce_engine_auth)],
)
async def approve_pending_preference(
    pending_id: str,
    request: ApprovePreferenceRequest,
) -> NamePreference:
    try:
        return _preference_service.approve_pending_preference(
            pending_id,
            approved_by_owner=request.approved_by_owner,
        )
    except Exception as error:
        raise _translate_error(error) from error


@router.get("/subjects/{subject_id}", dependencies=[Depends(enforce_rate_limit)])
async def get_subject(subject_id: int):
    try:
        return await _subject_service.get_subject(subject_id)
    except Exception as error:  # service errors become HTTP responses only at this boundary
        raise _translate_error(error) from error


@router.get("/search/subjects", dependencies=[Depends(enforce_rate_limit)])
async def search_subjects(
    q: str = Query(min_length=1, description="Bangumi subject keyword"),
    type: int | None = Query(default=None, description="Optional Bangumi subject type"),
    limit: int = Query(default=10, ge=1, le=100),
):
    try:
        return await _subject_service.search_subjects(q, type=type, limit=limit)
    except Exception as error:
        raise _translate_error(error) from error


@router.get("/characters/{character_id}", dependencies=[Depends(enforce_rate_limit)])
async def get_character(character_id: int):
    try:
        return await _character_service.get_character(character_id)
    except Exception as error:
        raise _translate_error(error) from error


@router.get("/images/{asset_id}", dependencies=[Depends(enforce_rate_limit), Depends(enforce_engine_auth)])
async def get_cached_image(asset_id: str) -> FileResponse:
    try:
        path = _image_cache.get_path(asset_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Image not found") from error
    if path is None:
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(path)


def get_image_cache() -> ImageCache:
    return _image_cache


async def close_services() -> None:
    """Application lifespan hook for the shared HTTP clients."""
    await _subject_service.client.aclose()
    await _character_service.client.aclose()
    await _moegirl_client.aclose()
    await _image_cache.aclose()
