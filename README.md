# EU AI Act Compliance Reviewer (Multi-Agent System)

This project is an advanced, Multi-Agent workflow system designed to analyze System Architecture Specifications and perform Gap Analysis against the EU AI Act using Advanced RAG (Retrieval-Augmented Generation) and Knowledge Graph representations.

## 🚀 Current Capabilities (Frontend UI Prototype)
Right now, the repository contains a **High-Fidelity Frontend Prototype** styled with an enterprise "Natural Tones" aesthetic. The current frontend is capable of:
- **Architecture Document Uploading:** File drops and selection.
- **Workflow Visualization (`AgentTrail`):** Simulating a Multi-Agent execution pipeline (Analyzer → Retriever → Auditor → Synthesizer).
- **Dual-Pane Gap Analysis UI (`SplitView`):** Showing identified system risks mapped directly to the specifically referenced EU AI Act original text highlights.

## 🏗️ Future Architecture & Capabilities

This application is set up for a heavy backend transition, incorporating LangGraph/CrewAI workloads, Graph Databases, and Vector Stores. The backend API routing and stubs have been drafted in `server.ts`.

### 1. Multi-Agent Roles
- **System Analyzer Agent:** Deconstructs uploaded system specs into standard configurations and component nodes (e.g., ASR, LLM, storage).
- **Legal Retriever Agent:** Formulates strategies based on system features and accesses the Vector and Graph databases to find appropriate legislation.
- **Compliance Auditor Agent:** Performs gap analysis mapped against the specified legal text to find vulnerabilities.
- **Report Synthesizer Agent:** Crafts a legally sound, structurally formatted report consumable by users.

### 2. Advanced RAG System (Graph + Vector)
- **Hierarchical Document Chunking:** Sub-documents linked to their parent source for context persistence.
- **Cross-Reference Resolution (Graph Database):** Automatically pulls connected legal materials (e.g., if Article 50 references Annex IV, Annex IV is included in the retrieval context using a graph traversal).

---

## 🔌 API Specification & Backend Architecture

The foundation for this infrastructure is built into `server.ts` using Express. The following endpoints have been prepared for the integration phase:

### `POST /api/documents/upload`
**Purpose:** Entry point for users to provide System Architecture Specifications.
- **Accepts:** `multipart/form-data` containing document files.
- **Process:** Initially configured with `multer` to accept in-memory uploads; future iterations will stream these files directly to the **System Analyzer Agent**.

### `POST /api/agents/analyze`
**Purpose:** Triggers the Multi-Agent orchestrator (Manager/Router).
- **Accepts:** `{ documentId: string }`
- **Process:** Connects the document to the orchestrator layer (LangGraph or AutoGen) to spawn the Agent Collective processing trail.

### `POST /api/llm/generate`
**Purpose:** The standard LLM gateway function.
- **Process:** An abstraction layer prepared to integrate `@google/genai` (Gemini API) and internal local/quantized model inference servers (vLLM) for high-scale document parsing.

### `POST /api/rag/query`
**Purpose:** Interaction layer with the Vector Database (e.g., Qdrant/Milvus).
- **Accepts:** `{ query: string, keywords: string[] }`
- **Output:** Vector similarity matches across processed AI Act hierarchical chunks.

### `POST /api/graph/query`
**Purpose:** Interaction layer with the Knowledge Graph Database (e.g., Neo4j).
- **Accepts:** `{ entityId: string }`
- **Output:** Extracts relational dependencies, resolving issues where legal references depend on external articles and annexes seamlessly for the Legal Retriever Agent.

---

## 🛠️ Development Instructions

### Running Locally
1. Clone the repository and install dependencies with `npm install`.
2. Start the development server using `npm run dev`. This will launch Vite encapsulated within the Express `server.ts` middleware.
3. Access the portal at `http://localhost:3000`.

### Building for Production
1. Build both frontend and backend using `npm run build`.
2. This runs `vite build` and bundles `server.ts` into a CommonJS server format.
3. Start the production bundle using `npm start`.

*The project natively supports hot module reloading constraints for stable iteration and provides standard `.env.example` configurations.*

---

## 🐳 Running the Full Stack (Docker Compose)

### Prerequisites
- Docker & Docker Compose v2+
- An LLM provider configured (local vLLM, OpenAI key, or Gemini key)

### Quick Start

```bash
# 1. Copy and configure environment
cp backend/.env.example backend/.env
# Edit backend/.env with your LLM_PROVIDER and API keys

# 2. Start all services
docker compose up --build

# Services:
#   Frontend:  http://localhost:3079
#   Backend:   http://localhost:8079
#   Qdrant:    http://localhost:6333
#   Neo4j:     http://localhost:7474 (browser) / bolt://localhost:7687

# 3. (First time, or after upgrading the ingestion pipeline) Ingest EU AI Act
docker compose exec backend python scripts/ingest_knowledge.py
# Expect ≥ 840 chunks (113 articles + 553 paragraphs + 13 annexes + 61 annex
# sub-points + 93 definitions + 13 chapters) and ≥ 1500 Neo4j edges.
```

### Knowledge Base & Metadata Config

The retriever is **metadata-first**: deterministic JSON files in
`backend/app/config/` drive article selection before any vector search.

| File | Purpose |
|---|---|
| `risk_domain_to_articles.json` | 8 Annex III high-risk domains → required articles + sub-points + concepts (rule layer) |
| `obligations.json` | Per `(article, actor)` obligation matrix consumed by the Auditor for grounded gap detection |
| `legal_ontology_v2.json` | Tech-term → legal-vocabulary mapping with `applicable_articles` + `annex_iii_subpoints` + confidence (v1 retained as fallback) |

All three files carry `needs_human_review: true` flags on individual entries;
they were LLM-drafted then reviewed against the EU AI Act source. To
re-validate the JSON schema after edits:

```bash
docker compose exec backend python -m pytest tests/unit/test_metadata_schemas.py
```

Re-running `scripts/ingest_knowledge.py` only refreshes Qdrant + Neo4j; it
does **not** read these metadata configs (they are loaded at backend startup
via `app/rag/metadata_store.py`).

### Architecture
```
┌─────────────┐     ┌──────────────┐     ┌─────────┐
│  React UI   │────▶│ FastAPI      │────▶│ Qdrant  │
│  (Vite)     │◀────│ + LangGraph  │────▶│ Neo4j   │
└─────────────┘ WS  └──────────────┘     └─────────┘
     :3000            :8000         Vector + Graph DB
```

### Environment Variables
See `backend/.env.example` for all configurable options including LLM provider, embedding model, and database connection strings.

---

## 🧪 Frontend Tests

Vitest unit tests run against `happy-dom`; Playwright E2E specs drive a real Chromium against the dockerised stack.

```bash
npm run test            # Vitest unit tests (one-shot)
npm run test:watch      # Vitest watch mode
npm run test:coverage   # Vitest with v8 coverage
npm run test:ui         # Vitest UI explorer
npm run test:e2e        # Playwright E2E (requires `docker compose up` running on :3079)
```

> Backend tests still run inside the container: `docker compose exec backend python -m pytest tests/`.
