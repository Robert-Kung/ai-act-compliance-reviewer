# Proposal: RAG Optimization

**Change:** `rag-optimization`
**Created:** 2026-05-20
**Updated:** 2026-05-21
**Status:** Draft

---

## 目標

確保 RAG pipeline 的資料正確性、連線穩定性與效能。包含：
1. 重建正確的 Qdrant BM25 sparse index 與 Neo4j knowledge base
2. 修補連線管理（singleton 取代每次建新連線）
3. 優化 graph expansion 並行與 ingest 批次處理

> **注意：** 以下項目已在 `agent-flow-overhaul` 中完成，本 proposal 不重複處理：
> - ~~Retrieval loop 10 個 query 改為 `asyncio.gather + Semaphore(5)` 並行~~ ✅

---

## 背景與動機

BM25 sparse index 因 Python `hash()` 隨機化完全失效（已修補 code，但現有 756 筆 chunks 需重新 ingest）。連線管理問題導致 ingest 時建立幾千個短命連線，效能與穩定性都受影響。Graph expansion 仍為串行，是 retrieval 的主要瓶頸。

---

## 範圍

### 做什麼

**P0 — 重建正確 Knowledge Base**
- 使用修復後的 `hashlib.md5` sparse index 重新 ingest EU AI Act XHTML
- 驗證 Qdrant collection：756 chunks，768-dim，dense + sparse 兩個 vector 都正確建立
- 驗證 Neo4j schema：Chapter / Article / Paragraph / Definition / Annex / Concept / Actor 節點與 CONTAINS / REFERENCES / REGULATES / IMPOSES_OBLIGATION_ON 關係完整建立（226 個 Article 節點）

**P0 — 連線管理重構**
- `get_qdrant_client()`：改為 module-level singleton，於 FastAPI lifespan 初始化
- `get_neo4j_driver()`：改為 module-level singleton，移除所有 per-query `await driver.close()` 呼叫
- `embed_text()`：改用 module-level shared `httpx.AsyncClient(timeout=60.0)`，不再每次建新 client

**P1 — Graph Expansion 並行**
- 現狀：每個 vector result 的 `await _graph_expand(nid)` 串行執行
- 改法：收集所有 unique node_id → 一次 `asyncio.gather(*[_graph_expand(nid) for nid in unique_ids])`
- 預期效果：retrieval 時間從 ~20-30s 降至 <5s

**P1 — Ingest 批次優化**
- Embed：收集所有 chunks → `asyncio.gather(*[embed_text(c.text) for c in chunks], Semaphore(10))` 批次 embed
- Upsert：改用 Qdrant `upsert(points=batch)` batch API，每 100 筆一批（現為逐筆 756 次 HTTP round-trip）

**P2 — Retrieval Score 校準（Task 4.10）**
- 針對 10 個代表性 query（覆蓋 8 個 Annex III domain）量測 top-20 recall
- 確認 `min_score=0.005` 下，domain required articles 的 recall ≥ 90%
- 若 recall 不足，根據實測調整 `min_score` 或 `top_k`
- 輸出校準報告（query → retrieved articles → hit/miss）

### 不做什麼

- 不更換向量模型（維持 `text-embedding-nomic-embed-text-v2-moe`，768-dim）
- 不重新設計 Neo4j schema
- 不加入 re-ranking（cross-encoder）— P3 工作
- 不做 Qdrant 分散式部署
- Admin UI 移至 `frontend-improvements` proposal

---

## Acceptance Criteria

- [ ] 重新 ingest 後，用 "Article 50 transparency obligation" 搜尋可命中正確的 BM25 sparse 結果
- [ ] Neo4j 有完整的 226 個 Article 節點與對應 REFERENCES 關係
- [ ] Qdrant / Neo4j client 為 singleton，ingest 時不再每筆建新連線（以 connection log 驗證）
- [ ] Graph expansion 改為並行後，retrieval p95 < 5s（10 query × graph expand 場景）
- [ ] Ingest 時間從逐筆 ~756 round-trip 降低到批次模式
- [ ] Task 4.10：10 query 測試集的 required articles recall ≥ 90%；校準報告產出

---

## 技術邊界

- Qdrant Admin API：`AsyncQdrantClient` 現有方法（`get_collection`, `scroll`, `search`, `upsert`）
- Neo4j：module-level driver singleton，`async_driver` 模式
- httpx：module-level `AsyncClient`，60s timeout
- 新增後端 endpoints（供 Admin UI 使用，由 `frontend-improvements` proposal 消費）：
  - `GET /api/v1/admin/knowledge-base/stats`
  - `POST /api/v1/admin/knowledge-base/search`
  - `POST /api/v1/admin/knowledge-base/ingest`
- 不需要新增外部服務

---

## 已知風險

| 風險 | 緩解方式 |
|---|---|
| 重新 ingest 期間 Qdrant collection 被清空，pipeline 回傳空結果 | 使用 blue-green collection 策略：建新 collection 完成後才切換指標；Admin UI 顯示服務中斷警告 |
| Ingest 批次並行可能打爆 embedding server rate limit | `asyncio.Semaphore(10)` 控制 embed 並行數，可透過 config 調整 |
| Neo4j driver singleton 在長時間閒置後 connection 失效 | 加入 health check + reconnect on error |
