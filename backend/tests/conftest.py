"""Shared test fixtures for the AI Act Guardian backend.

The job store is PostgreSQL-backed, so tests run against a real Postgres test
database (JSONB is Postgres-only). DSN defaults to a local `guardian_test`
database and is overridable via TEST_POSTGRES_DSN (set in CI). The DSN env is
applied BEFORE importing the app so `get_settings()` picks it up.
"""

import asyncio
import os

# Must be set before importing app.* so get_settings() reads the test DSN.
_TEST_DSN = os.environ.get(
    "TEST_POSTGRES_DSN",
    "postgresql+asyncpg://guardian:guardian@localhost:5432/guardian_test",
)
os.environ["POSTGRES_DSN"] = _TEST_DSN

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
import app.db.session as db_session
from app.db.session import Base
import app.db.models  # noqa: F401 — register JobRow on Base.metadata
from app.main import app


def _maintenance_dsn(dsn: str) -> str:
    """Same server, but the always-present `postgres` maintenance DB, for
    CREATE DATABASE (decoupled from whatever the app/test DB is named)."""
    return dsn.rsplit("/", 1)[0] + "/postgres"


def _reset_engine() -> None:
    """Drop the lazily-built engine so the next DB call rebuilds it in the
    current event loop (asyncpg connections are loop-bound)."""
    db_session._engine = None
    db_session._sessionmaker = None


@pytest.fixture(scope="session", autouse=True)
def _provision_test_db():
    """Create the test database (if missing) and all tables, once per session."""

    async def _create_database():
        import asyncpg

        db_name = _TEST_DSN.rsplit("/", 1)[1]
        raw = _maintenance_dsn(_TEST_DSN).replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(raw)
        try:
            exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", db_name)
            if not exists:
                await conn.execute(f'CREATE DATABASE "{db_name}"')
        finally:
            await conn.close()

    async def _create_tables():
        engine = create_async_engine(_TEST_DSN)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(_create_database())
    asyncio.run(_create_tables())
    yield


@pytest.fixture(autouse=True)
def _clean_db():
    """Truncate jobs + reset in-process store caches before each test."""

    async def _truncate():
        engine = create_async_engine(_TEST_DSN)
        async with engine.begin() as conn:
            await conn.execute(text("TRUNCATE TABLE jobs"))
        await engine.dispose()

    _reset_engine()
    asyncio.run(_truncate())
    # Reset the singleton's in-process pub/sub + translation caches.
    from app.services.job_store import job_store

    job_store._queues.clear()
    job_store._translations.clear()
    yield
    _reset_engine()


@pytest.fixture
def test_settings():
    """Override settings for testing — use local mocks."""
    return Settings(
        debug=True,
        llm_provider="local",
        vllm_base_url="http://mock-llm:8000/v1",
        vllm_api_key="test-key",
        vllm_default_model="test-model",
        embedding_provider="local",
        embedding_server_base_url="http://mock-embedding:8000",
        qdrant_host="localhost",
        qdrant_port=6333,
        neo4j_uri="bolt://localhost:7687",
        neo4j_user="neo4j",
        neo4j_password="test",
        postgres_dsn=_TEST_DSN,
    )


@pytest.fixture
async def async_client():
    """Async HTTP client for testing FastAPI endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def sample_document_text():
    """Sample architecture document for testing."""
    return """
# System Architecture: AI Customer Service Platform

## Components
1. **LLM Chat Engine**: GPT-based conversational AI handling customer queries.
   - No human oversight on responses
   - Processes customer personal data (name, email, purchase history)
   - Automated response generation without human review

2. **Sentiment Analysis Module**: Classifies customer emotions from text.
   - Emotion recognition from textual input
   - Used to route angry customers to human agents

3. **Recommendation Engine**: Product recommendations based on browsing history.
   - Processes behavioral data
   - Automated decision on product display
"""


@pytest.fixture
def mock_llm_response_features():
    """Mock LLM response for system feature extraction."""
    return {
        "features": [
            {
                "name": "LLM Chat Engine",
                "category": "llm",
                "risk_indicators": [
                    "no human oversight",
                    "processes personal data",
                    "automated decision",
                ],
                "description": "GPT-based conversational AI for customer queries",
            },
            {
                "name": "Sentiment Analysis Module",
                "category": "classification",
                "risk_indicators": ["emotion recognition"],
                "description": "Classifies customer emotions from text input",
            },
        ]
    }
