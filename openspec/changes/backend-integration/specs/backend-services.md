# Delta Spec: Backend Services Layer

## ADDED Requirements

### Requirement: LLM Client Factory
The system MUST provide a `get_llm_client()` and `get_default_model()` factory in `app/services/__init__.py` that returns the correct async OpenAI-compatible client based on `LLM_PROVIDER` env var (`local` | `openai` | `gemini`).

#### Scenario: Local vLLM provider
- GIVEN `LLM_PROVIDER=local`
- WHEN any agent calls `get_llm_client()`
- THEN an `AsyncOpenAI` client pointing to `VLLM_BASE_URL` is returned

#### Scenario: OpenAI provider
- GIVEN `LLM_PROVIDER=openai`
- WHEN any agent calls `get_llm_client()`
- THEN an `AsyncOpenAI` client with `OPENAI_API_KEY` is returned

#### Scenario: Missing API key
- GIVEN `LLM_PROVIDER=openai` and `OPENAI_API_KEY` is empty
- WHEN the application starts
- THEN startup fails with a clear `ValueError` (fail-fast)

---

### Requirement: LangGraph Pipeline Routing
The `orchestrator.py` MUST implement complete conditional edge routing:
- After Retriever → if legal chunks are empty → retry up to 2 times with broader queries, then proceed to Auditor
- After Auditor → if gaps include `needs_more_context` → route back to Retriever (max 2 retries), else route to Synthesizer
- Each agent node MUST broadcast an `AgentMessage` via the `on_message` callback before and after execution

#### Scenario: Successful pipeline run
- GIVEN a document with extractable AI features
- WHEN `run_compliance_job()` is called
- THEN messages are broadcast in order: Analyzer WORKING → Analyzer DONE → Retriever WORKING → ... → Synthesizer DONE
- AND a `GapReport` is returned

#### Scenario: Retriever retry on empty results
- GIVEN retrieved chunks are empty on first attempt
- WHEN the router evaluates the state
- THEN Retriever is called again with `retriever_retries += 1`
- AND after 2 retries, Auditor is called regardless

---

### Requirement: LegalChunk Key Consistency
All internal services MUST use a single canonical `LegalChunk` TypedDict key schema:
- `node_id` (not `chunk_id`) — the primary identifier
- `article`, `text`, `relevance_score`, `related_nodes`

#### Scenario: Hybrid retriever output
- GIVEN `hybrid_search()` returns results
- THEN each result dict has `node_id` key (not `chunk_id`)
- AND the result is usable directly as a `LegalChunk` TypedDict

---

### Requirement: Async Job Background Task
`documents.py` MUST use `asyncio.create_task()` (not deprecated `asyncio.get_event_loop()`) for background job execution.

#### Scenario: Document upload
- GIVEN a user uploads a valid document
- WHEN `POST /api/v1/documents/analyze` is called
- THEN a background task is created using `asyncio.create_task()`
- AND `{"job_id": "...", "status": "QUEUED"}` is returned within 200ms

---

## MODIFIED Requirements

### Requirement: Job Store Subscriber Pattern
The `Job` dataclass subscriber list MUST store only serialization-safe primitives; `asyncio.Queue` instances MUST be stored separately in a `_queues: dict[str, list[asyncio.Queue]]` dict on the `JobStore` class, not on the `Job` dataclass.

#### Scenario: WebSocket connects to completed job
- GIVEN a job is already `DONE`
- WHEN a WebSocket client connects
- THEN all prior messages are replayed
- AND the connection closes cleanly with a DONE status message
