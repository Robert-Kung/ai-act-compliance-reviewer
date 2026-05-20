# Technical Design: Backend Integration & Pipeline Activation

## Architecture Decision

The pipeline is already structurally complete. This change focuses on **wiring** existing components, not rewriting them. The core pattern:

```
Frontend (React)
    │
    ├─ POST /api/v1/documents/analyze  → job_id
    ├─ WS  /ws/v1/agents/status/{id}  → AgentMessage stream
    └─ GET /api/v1/reports/{id}        → GapReport
                │
         FastAPI (backend)
                │
         LangGraph Pipeline
           ┌───┴────────────────────────┐
           │  ComplianceState (TypedDict) │
           └───┬────────────────────────┘
               │
        ┌──────▼──────┐
        │   Analyzer  │  → LLM (vLLM/Gemini/OpenAI)
        └──────┬──────┘
        ┌──────▼──────┐
        │  Retriever  │  → Qdrant (dense+BM25) + Neo4j (2-hop)
        └──────┬──────┘    (retry ≤2 if empty)
        ┌──────▼──────┐
        │   Auditor   │  → LLM (structured JSON output)
        └──────┬──────┘    (retry → Retriever if needs_more_context)
        ┌──────▼──────┐
        │ Synthesizer │  → GapReport assembly
        └─────────────┘
```

## Fix 1: `services/__init__.py` — LLM Client Factory

```python
# Pattern: provider-keyed factory, singleton per process
from openai import AsyncOpenAI

def get_llm_client() -> AsyncOpenAI:
    settings = get_settings()
    if settings.llm_provider == "local":
        return AsyncOpenAI(base_url=settings.vllm_base_url, api_key=settings.vllm_api_key)
    elif settings.llm_provider == "openai":
        return AsyncOpenAI(api_key=settings.openai_api_key)
    elif settings.llm_provider == "gemini":
        # Gemini via OpenAI-compatible endpoint
        return AsyncOpenAI(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=settings.gemini_api_key,
        )
    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider}")

def get_default_model() -> str:
    settings = get_settings()
    provider_models = {
        "local": settings.vllm_default_model,
        "openai": settings.openai_model,
        "gemini": settings.gemini_model,
    }
    return provider_models[settings.llm_provider]
```

## Fix 2: `orchestrator.py` — LangGraph Conditional Edges

Conditional routing functions added alongside existing node functions:

```python
def route_after_retriever(state: ComplianceState) -> str:
    if not state["retrieval_results"] and state["retriever_retries"] < 2:
        return "retriever"  # retry
    return "auditor"

def route_after_auditor(state: ComplianceState) -> str:
    needs_more = any(g.id == "needs_more_context" for g in state["compliance_gaps"])
    if needs_more and state["retriever_retries"] < 2:
        return "retriever"  # re-retrieve with broader context
    return "synthesizer"
```

Graph wiring:
```python
graph.add_conditional_edges("retriever", route_after_retriever, {"retriever": "retriever", "auditor": "auditor"})
graph.add_conditional_edges("auditor", route_after_auditor, {"retriever": "retriever", "synthesizer": "synthesizer"})
```

## Fix 3: LegalChunk Key Normalization

`hybrid_retriever.py` will return `node_id` (renaming `chunk_id`). The `LegalChunk` TypedDict in `orchestrator.py` is already the canonical definition — all callers must conform to it.

## Fix 4: `job_store.py` — Queue Isolation

```python
class JobStore:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._queues: dict[str, list[asyncio.Queue]] = {}  # NOT on Job dataclass
```

`Job` dataclass drops the `subscribers` field entirely.

## Fix 5: `documents.py` — Asyncio Modernization

```python
# Replace:
asyncio.get_event_loop().call_soon_threadsafe(asyncio.ensure_future, coro)
# With:
asyncio.create_task(coro)
```

## Frontend Integration Design

State management (no new libraries — use React `useState` + `useEffect`):

```typescript
// App.tsx state shape
type AppState = "idle" | "uploading" | "analyzing" | "done" | "error"
const [appState, setAppState] = useState<AppState>("idle")
const [jobId, setJobId] = useState<string | null>(null)
const [agentMessages, setAgentMessages] = useState<AgentMessage[]>([])
const [report, setReport] = useState<GapReport | null>(null)
```

WebSocket hook (`useAgentStream`):
- Opens WS on `jobId` change
- Appends each message to `agentMessages`
- On Router DONE: fetches report, closes WS

## Environment Variable Startup Validation

In `main.py` lifespan, validate required vars before accepting traffic:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.llm_provider == "openai" and not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY required when LLM_PROVIDER=openai")
    if settings.llm_provider == "gemini" and not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY required when LLM_PROVIDER=gemini")
    yield
```
