# Tasks: RAG Optimization

**Change:** `rag-optimization`
**Created:** 2026-05-21
**Source:** design.md (post eng-review)

---

## 1. Phase 1 — Foundation (parallel)

- [x] 1.1 `graph_store.py` — Refactor to `GraphStore` class with `__new__` singleton; async driver via `AsyncGraphDatabase.driver()`; `close()` wired to FastAPI lifespan shutdown; remove all per-function `get_neo4j_driver()` + `await driver.close()` calls
- [x] 1.2 `vector_store.py` — Add module-level `_httpx_client: httpx.AsyncClient | None` and `_qdrant_client: AsyncQdrantClient | None` lazy singletons; `embed_text()` reuses shared client; `get_qdrant_client()` returns singleton
- [x] 1.3 `tests/unit/test_vector_store.py` (new) — Add 2 determinism tests: (a) same input → identical `(indices, values)` across two calls; (b) empty string → `([], [])`

## 2. Phase 2 — Ingestion Batching (after Phase 1)

- [x] 2.1 `ingestion.py` `store_vectors()` — Batch embed with `asyncio.gather(*[embed_text(c.text) for c in chunks], return_exceptions=True)` + `Semaphore(10)`; batch Qdrant upsert using `QDRANT_UPSERT_BATCH_SIZE = 100` constant
- [x] 2.2 `app/constants.py` — Add `QDRANT_UPSERT_BATCH_SIZE = 100`
- [x] 2.3 `ingestion.py` `store_graph()` — Rewrite to use `GraphStore` singleton: single `async with driver.session()` → `async with session.begin_transaction() as tx` → batch `tx.run()` → `tx.commit()` once

## 3. Phase 3 — Retrieval Optimization (after Phase 1)

- [x] 3.1 `hybrid_retriever.py` — Two-pass graph expansion: Pass 1 collect `unique_nids = {hit["node_id"] for hit in vector_results}`; Pass 2 `await asyncio.gather(*[_graph_expand(nid) for nid in unique_nids], return_exceptions=True)` with `Semaphore(10)`
- [x] 3.2 `hybrid_retriever.py` — Migrate `import logging` → `structlog`; replace `logging.getLogger(__name__)` with `structlog.get_logger()`

## 4. Phase 4 — Knowledge Base Rebuild (after Phases 1-3 merged)

- [x] 4.1 Run `python scripts/ingest_knowledge.py` against live Qdrant + Neo4j to rebuild 785 chunks with correct `hashlib.md5` BM25 sparse index (ingest: 4.5s vectors + 3.0s graph = 7.8s total)
- [x] 4.2 Verify: `"Article 50 transparency obligation"` search returns `art-50` in top-1 (score=0.591); Neo4j has 113 Article nodes (EU AI Act has 113 Articles; 226 was an overcount in the original proposal)

## 5. Phase 5 — Calibration (after Phase 4)

- [x] 5.1 `scripts/calibration.py` (new) — 10-query recall test covering 8 Annex III domains; measure top-20 recall at `min_score=0.005`; output hit/miss report per domain; OVERALL PASS 91.4% (32/35). Misses: art-13 in biometrics+justice_democracy queries, art-15 in critical_infrastructure query.
