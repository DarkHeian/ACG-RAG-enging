"""Lazy, in-process adapter for Python hosts such as QQbot."""

import asyncio
from collections.abc import Callable
from uuid import uuid4

from acg_rag_engine.schemas import EvidencePacket, QueryRequest
from acg_rag_engine.services import QueryEngine


class EmbeddedEngineAdapter:
    """No-port facade with explicit startup/shutdown lifecycle hooks."""

    def __init__(self, engine_factory: Callable[[], QueryEngine] = QueryEngine) -> None:
        self._engine_factory = engine_factory
        self._engine: QueryEngine | None = None
        self._lock = asyncio.Lock()

    async def startup(self) -> None:
        await self._ensure_engine()

    async def query(
        self,
        raw_query: str,
        *,
        caller_id: str = "embedded",
        request_id: str | None = None,
        force_refresh: bool = False,
        clarification_token: str | None = None,
    ) -> EvidencePacket:
        engine = await self._ensure_engine()
        return await engine.execute(
            QueryRequest(
                request_id=request_id or str(uuid4()),
                caller_id=caller_id,
                raw_query=raw_query,
                force_refresh=force_refresh,
                clarification_token=clarification_token,
            )
        )

    async def aclose(self) -> None:
        if self._engine is not None:
            await self._engine.aclose()
            self._engine = None

    async def _ensure_engine(self) -> QueryEngine:
        if self._engine is not None:
            return self._engine
        async with self._lock:
            if self._engine is None:
                self._engine = self._engine_factory()
        return self._engine
