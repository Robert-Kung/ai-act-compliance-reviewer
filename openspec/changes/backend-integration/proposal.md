# Proposal: Backend Integration & Pipeline Activation

## Intent

The frontend prototype is production-ready, and the database layer (Qdrant vector store + Neo4j knowledge graph) has been built and populated with EU AI Act knowledge. The backend code skeleton (FastAPI + LangGraph agents + RAG services) is written but not yet wired end-to-end. This change activates the full compliance pipeline so that real documents can be analyzed against the EU AI Act.

## Current State Audit (SDD Review)

### ✅ DONE — Infrastructure
| Component | Status | Notes |
|-----------|--------|-------|
| Qdrant (Vector DB) | ✅ Built | `eu_ai_act_chunks` collection exists; hybrid dense+BM25 |
| Neo4j (Graph DB) | ✅ Built | Schema constraints + Article/Chapter/Annex nodes ingested |
| FastAPI app skeleton | ✅ Built | `/api/v1/documents/analyze`, `GET /api/v1/reports/{job_id}`, `WS /ws/v1/agents/status/{job_id}` |
| LangGraph pipeline | ✅ Built | `ComplianceState` DAG: Analyzer → Retriever → Auditor → Synthesizer |
| Agent services | ✅ Built | `analyzer.py`, `retriever.py`, `auditor.py`, `synthesizer.py` |
| RAG services | ✅ Built | `hybrid_retriever.py` (Qdrant RRF + Neo4j 2-hop expansion) |
| Ingestion script | ✅ Built | `ingest_knowledge.py` + `ingestion.py` (XHTML hierarchical parser) |
| Pydantic models | ✅ Built | `GapReport`, `ComplianceGap`, `AgentMessage`, `JobStatus` |
| In-memory job store | ✅ Built | `job_store.py` (asyncio-safe, subscriber pattern) |
| Docker Compose | ✅ Built | Frontend + Backend + Qdrant + Neo4j services |
| Frontend UI | ✅ Built | AgentTrail, SplitView, UploadArea, Header components |

### ❌ NOT DONE — Integration Gaps
| Gap | Impact | Priority |
|-----|--------|----------|
| `services/__init__.py` missing `get_llm_client()` + `get_default_model()` | **Blocks all agents** — imports fail at runtime | 🔴 P0 |
| `orchestrator.py` LangGraph conditional edges not wired (retry logic stub) | Pipeline can't route between agents | 🔴 P0 |
| Frontend still uses hardcoded mock data (no API calls to backend) | Users cannot submit real documents | 🔴 P0 |
| `job_store.py` subscribers field on `Job` is not serializable — dataclass issues with asyncio.Queue | WebSocket connection broken | 🟠 P1 |
| No `.env` / environment variable validation at startup | Silent failures in prod | 🟠 P1 |
| Unit tests: `test_retriever.py`, `test_synthesizer.py` not verified against live implementations | Unknown test pass rate | 🟡 P2 |
| PostgreSQL persistent job store not implemented (in-memory only) | Jobs lost on restart | 🟡 P2 |
| No authentication / document ownership | Security gap | 🟡 P2 |

### 🔶 PARTIALLY DONE — Needs Validation
| Component | Issue |
|-----------|-------|
| `hybrid_retriever.py` | `LegalChunk` type mismatch — returns dicts with `chunk_id` key but `orchestrator.py` expects `node_id` |
| `documents.py` router | `_run_job_background` uses `asyncio.get_event_loop()` (deprecated in Python 3.10+) |
| `ingestion.py` | `build_sparse_vector` referenced in `vector_store.py` but may not be exported |

## Scope

**In scope (this change):**
- Wire `services/__init__.py` — LLM client factory
- Fix `orchestrator.py` — complete LangGraph conditional edges + state transitions
- Fix `LegalChunk` key inconsistency between `hybrid_retriever.py` and `orchestrator.py`
- Fix `job_store.py` subscriber serialization
- Fix `documents.py` asyncio deprecation
- Connect frontend `UploadArea` → `POST /api/v1/documents/analyze`
- Connect frontend `AgentTrail` → `WS /ws/v1/agents/status/{job_id}`
- Connect frontend `SplitView` → `GET /api/v1/reports/{job_id}`
- Add startup env validation + health check

**Out of scope (future changes):**
- PostgreSQL persistent store
- User authentication
- Full test coverage expansion

## Approach

1. **Backend bug fixes first** — fix all P0 blockers in services layer so the pipeline can run locally
2. **Integration smoke test** — verify end-to-end via `curl` / Postman with a sample document before touching frontend
3. **Frontend wiring** — replace mock data with real API calls using `fetch` + WebSocket hooks
4. **Docker Compose validation** — confirm all services start and connect correctly
