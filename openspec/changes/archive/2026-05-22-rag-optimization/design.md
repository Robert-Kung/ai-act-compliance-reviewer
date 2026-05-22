# Design: RAG Optimization

**Change:** `rag-optimization`
**Reviewed:** 2026-05-21 (plan-eng-review)
**Status:** Ready to implement

---

## Architecture

```
INGEST PIPELINE — target state
─────────────────────────────────────────────────────────────────────
.xhtml → EUAIActIngestionPipeline.parse() → [LegalChunk × ~756]
                │
  ┌─────────────┴──────────────────────┐
  │ store_vectors (batched)            │ store_graph (transactional)
  │                                   │
  │ gather(Semaphore(10)):             │ GraphStore().bulk_ingest():
  │   embed_text(chunk.text)          │   async with driver.session() as s:
  │   [shared httpx.AsyncClient]      │     async with s.begin_transaction() as tx:
  │                                   │       for chunk in chunks: tx.run(...)
  │ upsert(points=batch[100])         │     tx.commit()
  └───────────────────────────────────┘
  756 chunks → 8 Qdrant calls         756 chunks → 1 transaction


RETRIEVAL PIPELINE — target state
─────────────────────────────────────────────────────────────────────
query → hybrid_search()
         _qdrant_client [module singleton]
         embed_text()   [shared httpx.AsyncClient singleton]
         build_sparse_vector()
         client.query_points() [RRF fusion]
         ↓ vector_results (up to 20 hits)

         Pass 1: unique_nids = {hit["node_id"] for hit in vector_results}
         Pass 2: expansions = await gather(
                   *[_graph_expand(nid) for nid in unique_nids],
                   Semaphore(10)
                 )
                 [GraphStore singleton driver, session per coroutine]
         ↓ merge, dedup → LegalChunk list


CONNECTION SINGLETONS
─────────────────────────────────────────────────────────────────────
graph_store.py:
  class GraphStore:
    _instance: GraphStore | None = None   # __new__ singleton
    driver: AsyncDriver                   # neo4j.AsyncGraphDatabase.driver()
    close() → called in FastAPI lifespan shutdown

vector_store.py:
  _httpx_client: httpx.AsyncClient | None = None   # lazy module singleton, timeout=60s
  _qdrant_client: AsyncQdrantClient | None = None  # lazy module singleton
```

---

## Decisions from Plan Review

| # | Decision | Choice |
|---|---|---|
| D1 | XHTML pre-processed version | Keep XHTML as-is; parse on each ingest |
| D2 | Neo4j singleton pattern | `GraphStore` class with `__new__`, async driver, transaction per batch |
| D3 | Qdrant re-ingest downtime | Same collection, off-hours; no blue-green |
| D4 | Graph expansion parallelization | Two-pass: collect unique node_ids → `asyncio.gather` |
| D5 | Qdrant upsert batch size | 100 per call; constant `QDRANT_UPSERT_BATCH_SIZE = 100` in `constants.py` |
| D6 | `build_sparse_vector` tests | 2 new unit tests in `test_vector_store.py` |

---

## NOT in scope

- **Blue-green Qdrant collection alias** — not needed; re-ingest runs off-hours
- **XHTML pre-processed JSON snapshot** — XHTML is static, parser is deterministic; no second source of truth
- **Admin UI** (`/admin/knowledge-base`) — moved to `frontend-improvements` proposal; backend endpoints here, frontend there
- **Neo4j full-text index** or query performance beyond connection pool — P3
- **Re-ranking (cross-encoder)** — explicitly deferred in proposal

---

## What already exists

| Component | Status | Implication |
|---|---|---|
| `build_sparse_vector()` with `hashlib.md5` | ✅ Code fix already applied | P0 KB rebuild = just run the script |
| `hybrid_search()` with `min_score=0.005` | ✅ Already correct | No change to query logic |
| `ingest_knowledge.py` parse→store pipeline | ✅ Exists | Only needs batching + singleton wiring |
| `test_ingestion.py` parser tests (14 tests) | ✅ Good coverage | Only need to add vector_store tests |

---

## Implementation Tasks

Synthesized from review findings. Each task derives from a specific finding.

### Lane A — graph_store.py (foundation, start first)
- [ ] **T1 (P0, human: ~1h / CC: ~10min)** — graph_store.py — Refactor to `GraphStore` class with `__new__` singleton
  - Surfaced by: Architecture D2 — every function creates+closes driver, hundreds of cycles per ingest
  - Files: `backend/app/rag/graph_store.py`, `backend/main.py` (lifespan close)
  - Verify: `GraphStore() is GraphStore()` → True; ingest no longer logs "new connection" per operation

### Lane B — vector_store.py (can run parallel to Lane A)
- [ ] **T2 (P0, human: ~30min / CC: ~5min)** — vector_store.py — Module-level `_httpx_client` + `_qdrant_client` singletons
  - Surfaced by: Architecture — `embed_text()` creates new `httpx.AsyncClient` per call; `get_qdrant_client()` creates new Qdrant client per search
  - Files: `backend/app/rag/vector_store.py`
  - Verify: two calls to `embed_text()` reuse same client object (assert `id(client)` same in test)

### Lane C — ingestion batching (after T1 + T2)
- [ ] **T3 (P1, human: ~45min / CC: ~10min)** — ingestion.py — Batch embed (`asyncio.gather + Semaphore(10)`) + batch Qdrant upsert (`QDRANT_UPSERT_BATCH_SIZE = 100`)
  - Surfaced by: Performance D5 — 756 serial embed calls + 756 single-point upserts
  - Files: `backend/app/rag/ingestion.py`, `backend/app/config/constants.py`
  - Verify: 150 chunks → exactly 2 Qdrant `upsert()` calls (mock assert `call_count == 2`)

- [ ] **T4 (P1, human: ~30min / CC: ~5min)** — ingestion.py — `store_graph()` uses `GraphStore` transaction-per-batch
  - Surfaced by: Architecture D2 user direction — single session, explicit transaction, commit once
  - Files: `backend/app/rag/ingestion.py` (store_graph method)
  - Verify: ingest 50 chunks → `begin_transaction` called once (not 50 times)

### Lane D — hybrid_retriever.py two-pass (after T1)
- [ ] **T5 (P1, human: ~30min / CC: ~5min)** — hybrid_retriever.py — Two-pass graph expansion
  - Surfaced by: Code Quality D4 — serial `for hit in results: await _graph_expand(nid)` with per-call driver creation
  - Files: `backend/app/rag/hybrid_retriever.py`
  - Verify: 5 hits with 2 duplicate node_ids → `_graph_expand` called 3 times, not 5

### Lane E — independent quality fixes
- [ ] **T6 (P2, human: ~5min / CC: ~2min)** — hybrid_retriever.py — Migrate from `import logging` to `structlog`
  - Surfaced by: Code Quality — only file still using standard logging; inconsistent with all other service files
  - Files: `backend/app/rag/hybrid_retriever.py`
  - Verify: `import structlog` present, `logging` removed

- [ ] **T7 (P0, human: ~20min / CC: ~5min)** — tests — Add `test_vector_store.py` with 2 `build_sparse_vector` determinism tests
  - Surfaced by: Test Review D6 — CRITICAL: BM25 fix is unverified; regression would silently break BM25 matching
  - Files: `backend/tests/unit/test_vector_store.py` (new)
  - Verify: (1) same input → identical (indices, values) on two calls; (2) empty string → ([], [])

### Final step — KB rebuild + calibration
- [ ] **T8 (P0, run after T1-T5 merged)** — Run `python scripts/ingest_knowledge.py` against live Qdrant+Neo4j
  - Surfaced by: Proposal P0 — existing 756 chunks have broken BM25 sparse index (Python hash() era)
  - Verify: `"Article 50"` search returns `art-50` chunk in top-5; Neo4j has 226 Article nodes

- [ ] **T9 (P2, after T8)** — scripts/calibration.py — 10-query recall test for `min_score=0.005`
  - Surfaced by: Task 4.10 — confirm recall ≥ 90% for required articles per domain
  - Files: `backend/scripts/calibration.py` (new)
  - Verify: output report shows hit/miss per domain

---

## Failure Modes

| Codepath | Realistic failure | Test? | Error handling? | Silent? |
|---|---|---|---|---|
| `GraphStore.__new__` lazy init | Neo4j unreachable at first call → `ServiceUnavailable` | ❌ | exception propagates to caller | no |
| `_httpx_client` embed on timeout | httpx read timeout → exception | ❌ | currently bare `raise_for_status()` → HTTP error | no |
| `asyncio.gather` embed batch | One embed fails → all tasks cancelled | ❌ | `return_exceptions=True` recommended | **silent if not checked** |
| `store_graph` transaction commit | Neo4j write conflict mid-transaction | ❌ | Neo4j driver retries; if unresolved, exception | no |
| Two-pass graph expansion | `_graph_expand` exception for 1 nid | ❌ | `return_exceptions=True` in gather + log | no |

**Critical gaps (no test + no error handling + would be silent):**
- `asyncio.gather` embed batch: if `return_exceptions=False` (default), one failed embed cancels ALL. Should use `return_exceptions=True` and log/skip failed embeds.

---

## Parallelization Strategy

```
Lane A: T1 (graph_store.py GraphStore class)
Lane B: T2 (vector_store.py singletons)
   ↓ merge
Lane C: T3 + T4 (ingestion batch — depends on T1 + T2)
Lane D: T5 (hybrid_retriever two-pass — depends on T1)
Lane E: T6 + T7 (independent, no deps)
   ↓ all merge
T8: run re-ingest
T9: calibration
```

Lanes A + B + E can run in parallel from the start. C + D after A+B merge.

---

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Codex Review | `/codex review` | Independent 2nd opinion | 1 | PASS | 3 findings, 3 fixed |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 2 | CLEAR | 6 issues, 1 critical gap |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

- **CRITICAL GAP:** `build_sparse_vector` determinism unverified — T7 (`test_vector_store.py`) is mandatory before merge
- **UNRESOLVED:** 0 unresolved decisions
- **VERDICT:** ENG CLEARED — ready to implement (T1→T2→T3+T4+T5→T8→T9 sequence)

---

## Worktree Execution

| Step | Modules touched | Depends on |
|---|---|---|
| T1 GraphStore class | `rag/graph_store.py`, `main.py` | — |
| T2 Vector singleton | `rag/vector_store.py` | — |
| T3+T4 Ingest batch | `rag/ingestion.py`, `config/constants.py` | T1, T2 |
| T5 Two-pass expand | `rag/hybrid_retriever.py` | T1 |
| T6 Logging fix | `rag/hybrid_retriever.py` | — (but conflicts with T5) |
| T7 Tests | `tests/unit/test_vector_store.py` | T2 |

> Conflict: T5 and T6 both touch `hybrid_retriever.py`. Bundle them in same lane.
