# AI Act Guardian — Testing Strategy

## Overview

Testing is organized in three tiers: **Unit → Integration → E2E**.
Each tier gates the next — if unit tests fail, integration tests won't run.

---

## Test Structure

```
backend/tests/
├── conftest.py              # Shared fixtures (test client, mock DB, mock LLM)
├── unit/                    # Fast, isolated, no external deps
│   ├── test_analyzer.py    # System Analyzer Agent logic
│   ├── test_auditor.py     # Compliance Auditor Agent logic
│   ├── test_synthesizer.py # Report Synthesizer logic
│   ├── test_retriever.py   # Query generation, dedup logic
│   ├── test_models.py      # Pydantic model validation
│   └── test_config.py      # Settings loading
├── integration/             # Requires running services (DB, LLM)
│   ├── test_api.py         # FastAPI endpoint tests
│   ├── test_websocket.py   # WebSocket connection + message flow
│   ├── test_rag_pipeline.py# Vector search + graph traversal
│   └── test_orchestrator.py# Full LangGraph pipeline execution
└── e2e/                     # Full system tests (Docker Compose up)
    ├── test_upload_flow.py  # Upload → Agent Trail → Report
    └── test_error_cases.py  # Failure modes, retries, timeouts
```

---

## Test Tiers

### Tier 1: Unit Tests (`pytest backend/tests/unit/`)
- **Speed:** < 5 seconds total
- **Dependencies:** None (all mocked)
- **Coverage target:** 80%+ on business logic
- **What we test:**
  - Pydantic model validation (valid/invalid inputs)
  - Agent prompt construction
  - LLM response parsing (mock responses)
  - Query generation from system features
  - Report summary computation
  - Config loading from env vars

### Tier 2: Integration Tests (`pytest backend/tests/integration/`)
- **Speed:** < 60 seconds
- **Dependencies:** Docker services (Neo4j, Qdrant, Postgres) + mock LLM
- **What we test:**
  - API endpoint request/response contracts
  - WebSocket connection lifecycle
  - Database CRUD operations
  - Vector store insert + search
  - Graph store insert + traversal
  - LangGraph state transitions

### Tier 3: E2E Tests (`pytest backend/tests/e2e/`)
- **Speed:** < 5 minutes
- **Dependencies:** Full Docker Compose stack + real/mock LLM
- **What we test:**
  - Complete upload → analysis → report flow
  - WebSocket real-time updates received correctly
  - Error handling (invalid files, LLM timeout, DB connection lost)
  - Concurrent job execution

---

## Running Tests

```bash
# Unit tests (fast, no deps)
cd backend && pytest tests/unit/ -v --cov=app --cov-report=term-missing

# Integration tests (requires Docker services)
cd backend && pytest tests/integration/ -v

# E2E tests (requires full stack)
docker-compose up -d && pytest backend/tests/e2e/ -v

# All tests with coverage
cd backend && pytest --cov=app --cov-report=html
```

---

## CI/CD Integration

Tests run on every commit:
1. `pre-commit`: Unit tests (must pass to commit)
2. `push`: Unit + Integration (via CI)
3. `PR merge`: Full E2E suite

---

## Mock Strategy

### Mock LLM Responses
- Store sample LLM responses in `backend/tests/fixtures/`
- Use `unittest.mock.patch` to intercept `openai.AsyncOpenAI` calls
- Validate prompt construction without hitting real APIs

### Mock Database
- Use `testcontainers` or in-memory SQLite for PostgreSQL tests
- Use Qdrant's in-memory mode for vector search tests
- Use Neo4j test container for graph tests

---

## Commit Checkpoints

Git commit after each phase completion:
- Phase 1 (foundation): `feat: backend skeleton + docker setup`
- Phase 2 (RAG): `feat: knowledge ingestion pipeline`
- Phase 3 (agents): `feat: multi-agent LangGraph pipeline`
- Phase 4 (API): `feat: REST + WebSocket API layer`
- Phase 5 (integration): `feat: frontend-backend integration`
