# Tasks: Backend Integration & Pipeline Activation

## 1. Backend P0 Fixes (Blocks everything)

- [x] 1.1 Create `backend/app/services/__init__.py` — implement `get_llm_client()` and `get_default_model()` factory with `local | openai | gemini` support
- [x] 1.2 Add startup env validation in `backend/app/main.py` lifespan — fail fast if required API keys are missing
- [x] 1.3 Fix `job_store.py` — move `asyncio.Queue` subscriber lists off `Job` dataclass into `_queues: dict[str, list[Queue]]` on `JobStore`
- [x] 1.4 Fix `documents.py` — replace deprecated `asyncio.get_event_loop().call_soon_threadsafe()` with `asyncio.create_task()`
- [x] 1.5 Fix `hybrid_retriever.py` — rename `chunk_id` key to `node_id` in all returned dicts to match `LegalChunk` TypedDict

## 2. LangGraph Pipeline Wiring

- [x] 2.1 Complete `orchestrator.py` — add `route_after_retriever()` and `route_after_auditor()` conditional routing functions
- [x] 2.2 Wire conditional edges in `build_graph()` — connect `retriever → router → auditor → router → synthesizer` with retry logic
- [x] 2.3 Add WORKING-status `AgentMessage` broadcast at the START of each node (currently only DONE is broadcast)
- [x] 2.4 Add `retriever_retries` increment logic in `retrieve_legal_context` node

## 3. Backend Smoke Test

- [x] 3.1 Start Docker Compose services (`docker compose up qdrant neo4j`)
- [x] 3.2 Verify `GET /api/v1/health` returns 200 with correct provider info
- [x] 3.3 Smoke test with `curl -F "file=@ARCHITECTURE_SPEC.md" http://localhost:8000/api/v1/documents/analyze` — confirm `job_id` returned
- [x] 3.4 Connect WebSocket client (wscat or Postman) to `/ws/v1/agents/status/{job_id}` and verify message stream

## 4. Frontend API Wiring

- [x] 4.1 Create `src/hooks/useDocumentUpload.ts` — `fetch` wrapper for `POST /api/v1/documents/analyze`
- [x] 4.2 Create `src/hooks/useAgentStream.ts` — WebSocket hook that streams `AgentMessage[]` and calls back on DONE
- [x] 4.3 Update `App.tsx` — replace mock state with `jobId`, `agentMessages`, `report` state driven by hooks
- [x] 4.4 Update `UploadArea.tsx` — call `useDocumentUpload` on file submit, store `job_id`, trigger analysis view
- [x] 4.5 Update `AgentTrail.tsx` — accept `agentMessages: AgentMessage[]` prop instead of hardcoded steps
- [x] 4.6 Update `SplitView.tsx` — accept `report: GapReport` prop, render real gaps + references
- [x] 4.7 Remove all hardcoded mock data arrays from component files

## 5. Integration Validation

- [x] 5.1 End-to-end test: upload `ARCHITECTURE_SPEC.md` via browser UI → watch AgentTrail live → view final report
  - ✓ Verified 2026-05-20. Full pipeline ran (20s): Analyzer → Retriever (756 chunks) → Auditor → Synthesizer. Report rendered with 1 HIGH RISK + 2 WARNING, ART-14 cited.
  - Fixes applied: server.ts proxy middleware (http-proxy-middleware), AgentTrail.tsx WS URL (was hardcoded `localhost:8001`), vite.config.ts `VITE_PROXY_TARGET` env var, ports remapped to 8079/3079 (host conflict).
- [x] 5.2 Verify error path: disconnect Qdrant mid-run → confirm error message shown in UI
  - ⚠️ FINDING: `hybrid_retriever.py:102-104` catches all Qdrant errors and returns `[]` (graceful degradation). Pipeline completes with LLM-only results; right panel shows empty citations but no explicit user-facing warning.
  - Follow-up: surface a "⚠️ Limited Context — vector search unavailable" banner in `SplitView.tsx` when `retrieval_results` is empty due to an error.
- [x] 5.3 Run existing unit test suite: `cd backend && python -m pytest tests/unit/ -v` — fix any failures
- [x] 5.4 Verify Docker Compose full-stack startup: `docker compose up --build` — all services healthy
  - ✓ Verified 2026-05-20. All 5 services up: qdrant, neo4j (healthy), postgres (healthy), backend, frontend. Health: `{"status":"healthy","llm_provider":"local","embedding_provider":"local"}`.

## 6. Config Cleanup

- [x] 6.1 Create `.env.example` from `backend/app/config.py` — document all required env vars with descriptions
- [x] 6.2 Update `README.md` — add "Running the Full Stack" section with actual Docker Compose instructions
