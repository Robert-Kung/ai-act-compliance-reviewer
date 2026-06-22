"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import agents, documents, reports


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown lifecycle."""
    import structlog

    log = structlog.get_logger()

    # Startup: validate required environment
    settings = get_settings()
    if settings.llm_provider == "openai" and not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY required when LLM_PROVIDER=openai")
    if settings.llm_provider == "gemini" and not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY required when LLM_PROVIDER=gemini")

    # Reconcile jobs interrupted by a restart (QUEUED/PROCESSING → FAILED).
    # A persistence feature should hard-fail startup if the DB is unreachable
    # rather than boot into a broken half-state.
    from app.services.job_store import job_store

    try:
        await job_store.reconcile_interrupted()
    except Exception as exc:  # noqa: BLE001
        log.error("startup_reconcile_failed", error=str(exc))
        raise RuntimeError(
            "Database unreachable or unmigrated at startup. "
            "Run `alembic upgrade head` and verify POSTGRES_DSN."
        ) from exc

    yield

    # Shutdown: close shared clients + dispose the DB engine
    from app.db.session import dispose_engine
    from app.rag.graph_store import GraphStore
    from app.rag.vector_store import close_clients

    if GraphStore._instance is not None:
        await GraphStore().close()
    await close_clients()
    await dispose_engine()


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(documents.router, prefix="/api/v1")
app.include_router(agents.router, prefix="/ws/v1")
app.include_router(reports.router, prefix="/api/v1")


@app.get("/api/v1/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": settings.app_version,
        "llm_provider": settings.llm_provider,
        "embedding_provider": settings.embedding_provider,
    }
