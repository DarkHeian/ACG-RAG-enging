"""FastAPI entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from acg_rag_engine.api.routes import close_services, router


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await close_services()


app = FastAPI(
    title="ACG RAG Engine",
    description="Minimal Bangumi integration skeleton for a future local ACG knowledge engine.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(router)
