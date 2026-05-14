"""Shared test fixtures for the AI Act Guardian backend."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import app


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
        postgres_dsn="sqlite+aiosqlite:///test.db",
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
