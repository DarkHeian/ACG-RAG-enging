"""Thin HTTP routes. Keep platform-specific behavior out of services and clients."""

import httpx
from fastapi import APIRouter, HTTPException, Query

from acg_rag_engine.services import CharacterService, SubjectService


router = APIRouter()
_subject_service = SubjectService()
_character_service = CharacterService()


def _translate_error(error: Exception) -> HTTPException:
    if isinstance(error, RuntimeError):
        return HTTPException(status_code=503, detail=str(error))
    if isinstance(error, httpx.HTTPStatusError):
        return HTTPException(status_code=error.response.status_code, detail="Bangumi API request failed")
    if isinstance(error, httpx.HTTPError):
        return HTTPException(status_code=502, detail="Bangumi API is unavailable")
    return HTTPException(status_code=500, detail="Unexpected server error")


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/subjects/{subject_id}")
async def get_subject(subject_id: int):
    try:
        return await _subject_service.get_subject(subject_id)
    except Exception as error:  # service errors become HTTP responses only at this boundary
        raise _translate_error(error) from error


@router.get("/search/subjects")
async def search_subjects(
    q: str = Query(min_length=1, description="Bangumi subject keyword"),
    type: int | None = Query(default=None, description="Optional Bangumi subject type"),
    limit: int = Query(default=10, ge=1, le=100),
):
    try:
        return await _subject_service.search_subjects(q, type=type, limit=limit)
    except Exception as error:
        raise _translate_error(error) from error


@router.get("/characters/{character_id}")
async def get_character(character_id: int):
    try:
        return await _character_service.get_character(character_id)
    except Exception as error:
        raise _translate_error(error) from error


async def close_services() -> None:
    """Application lifespan hook for the shared HTTP clients."""
    await _subject_service.client.aclose()
    await _character_service.client.aclose()
