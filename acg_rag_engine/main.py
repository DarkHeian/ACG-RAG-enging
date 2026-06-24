"""FastAPI entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from acg_rag_engine.api.routes import close_services, get_image_cache, router
from acg_rag_engine.config import get_settings
from acg_rag_engine.services.image_cache import cleanup_loop


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    async with cleanup_loop(get_image_cache(), settings.image_cleanup_interval_hours):
        try:
            yield
        finally:
            await close_services()


app = FastAPI(
    title="ACG RAG Engine",
    description="Minimal Bangumi integration skeleton for a future local ACG knowledge engine.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(router)
