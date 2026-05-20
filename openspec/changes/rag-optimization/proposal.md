# Proposal: RAG Optimization

**Change:** `rag-optimization`
**Created:** 2026-05-20
**Status:** Draft

---

## 目標

優化 RAG pipeline 的效能、正確性與可觀察性。包含：
1. 確認 Qdrant 與 Neo4j 的資料品質，重建正確的 BM25 sparse index
2. 修補效能瓶頸（串行查詢、每次建新連線）
3. 提供前端 Admin UI，讓使用者可以瀏覽 EU AI Act 知識庫的設置結果

---

## 背景與動機

來自 2026-05-20 code review 的發現：

**正確性問題（已部分修復）：**
- BM25 sparse index 因 Python `hash()` 隨機化完全失效 → 已修，但現有 756 筆 chunks 需要重新 ingest
- Qdrant 與 Neo4j 目前缺乏可見性，無法確認資料是否正確建立

**效能問題（尚未修復）：**
- 10 個 retrieval query 串行執行（應 `asyncio.gather`）
- 每個 vector result 的 graph expansion 串行（應 batch gather）
- `get_qdrant_client()` / `get_neo4j_driver()` 每次呼叫都建新連線，ingest 時建立幾千個連線
- `httpx.AsyncClient` 每次 embed_text 都建新 client，無 timeout 設定
- Ingest 時 embed + upsert 逐筆串行（756 次 HTTP round-trip）

---

## 範圍

### 做什麼

**P0 — 重建正確 Knowledge Base**
- 使用修復後的 `hashlib.md5` 重新 ingest EU AI Act XHTML
- 驗證 Qdrant collection：756 chunks，768-dim，dense + sparse 兩個 vector 都正確
- 驗證 Neo4j schema：Chapter / Article / Paragraph / Definition / Annex / Concept / Actor 節點與 CONTAINS / REFERENCES / REGULATES / IMPOSES_OBLIGATION_ON 關係都正確建立

**P0 — 連線管理重構**
- `get_qdrant_client()`：改為 module-level singleton（FastAPI lifespan 初始化）
- `get_neo4j_driver()`：改為 module-level singleton，移除所有 `await driver.close()` per-query 呼叫
- `embed_text()`：改用 module-level shared `httpx.AsyncClient(timeout=60.0)`

**P1 — 效能優化**
- Retrieval loop：`for query in queries: await hybrid_search(query)` → `asyncio.gather(*[hybrid_search(q) for q in queries])`
- Graph expansion：每個 vector result 的 `await _graph_expand(nid)` → 收集所有 unique node_id，一次 `asyncio.gather`
- Ingest embed：收集所有 chunks → `asyncio.gather(*[embed_text(c.text) for c in chunks])` 批次 embed
- Ingest upsert：改用 Qdrant `upsert(points=batch)` batch API，每 100 筆一批

**P1 — Frontend Admin UI**
- `/admin/knowledge-base` 頁面：
  - Qdrant：顯示 collection 名稱、vectors 數量、向量維度、dense/sparse 設定
  - Qdrant：可搜尋（輸入 query，顯示 top-K 結果 + relevance score）
  - Neo4j：顯示節點數量（按 label 分組）、關係數量（按 type 分組）
  - Neo4j：可依 article_id 查詢相關節點（2-hop expand 結果視覺化）
- `/admin/knowledge-base/ingest` 功能：
  - 觸發重新 ingest（顯示進度：parsing / embedding / upserting / graph building）
  - 顯示最後一次 ingest 的時間與結果統計

**P2 — Retrieval 品質驗證**
- 加入 retrieval 評估腳本：給定 10 個測試 query，顯示 top-5 結果的 article 與 relevance score
- 比較 dense-only vs dense+BM25 hybrid 結果差異

### 不做什麼

- 不更換向量模型（維持 `text-embedding-nomic-embed-text-v2-moe`，768-dim）
- 不重新設計 Neo4j schema（已經很完整）
- 不加入 re-ranking（cross-encoder）— 這是 P3 工作
- 不做 Qdrant 分散式部署

---

## Acceptance Criteria

- [ ] 重新 ingest 後 Qdrant 有正確的 BM25 sparse index（可用 "Article 50" 關鍵字搜尋驗證）
- [ ] Neo4j 有完整的 226 個 Article 節點與對應 REFERENCES 關係
- [ ] 10 個 retrieval query 改為 `asyncio.gather` 並行，單次 retrieval 時間 < 5s（原本 ~20-30s）
- [ ] Qdrant/Neo4j client 改為 singleton，ingest 時不再每筆建新連線
- [ ] Admin UI `/admin/knowledge-base` 可正確顯示 collection stats
- [ ] Admin UI 可執行測試搜尋並顯示結果

---

## 技術邊界

- Qdrant Admin API：使用 `AsyncQdrantClient` 現有方法（`get_collection`, `scroll`, `search`）
- Neo4j Admin 查詢：新增 `query_stats()` 函數回傳 node/edge counts
- 新增後端 endpoints：`/api/v1/admin/knowledge-base/stats`、`/api/v1/admin/knowledge-base/search`、`/api/v1/admin/knowledge-base/ingest`
- 不需要新增外部服務

---

## 已知風險

| 風險 | 緩解方式 |
|---|---|
| 重新 ingest 期間 pipeline 會回傳空結果（Qdrant 被清空） | Admin UI 的 ingest 按鈕加「服務中斷警告」；考慮用 blue-green collection（建新 collection 後切換指標） |
| asyncio.gather 並行可能打爆 embedding server 的 rate limit | 加入 semaphore 控制並行數（e.g. `asyncio.Semaphore(5)`） |
