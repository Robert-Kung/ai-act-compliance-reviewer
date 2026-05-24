# Tasks: RAG Data Fidelity & Graph Leverage

**Change:** `rag-data-and-graph-alignment`
**Created:** 2026-05-25
**Source:** proposal.md + design.md

---

## Parallelization Lanes

| Lane | 內容 | 主要 modules | 依賴 |
|---|---|---|---|
| **A** | 資料保真 | `app/rag/ingestion.py`, `app/rag/graph_store.py` | 獨立 |
| **B** | Metadata 預處理 | `app/config/*.json` | 獨立（不依賴 A 修完） |
| **C** | Retriever 重構 | `app/rag/metadata_store.py`, `app/rag/graph_retriever.py`, `app/rag/vector_reranker.py`, `app/rag/hybrid_retriever.py`, `app/services/retriever.py` | 依賴 B 第一份 metadata |
| **D** | Agent / pipeline 對齊 | `app/services/analyzer.py`, `app/services/auditor.py`, `app/prompts/*.md`, frontend debug view | 依賴 C 介面 freeze |

---

## 1. Backend — 資料保真（Lane A）

### 1.1 Annex 子點 parsing
- [ ] 1.1.1 修改 `backend/app/rag/ingestion.py`：Annex 解析路徑加入子點偵測（regex `^\s*(\d+)\.\s+(.+?)[：:]`）
- [ ] 1.1.2 子點 chunk id 規則 `annex-{roman_lower}-{N}`（D5）；存為 `LegalChunk` with `level="annex_subpoint"`、`parent_id={annex_id}`
- [ ] 1.1.3 Neo4j 端用 `(:Annex)` 加 `parent_id` 屬性（D 中 open question 2 結論）
- [ ] 1.1.4 unit test `backend/tests/unit/test_ingestion_annex.py`：Annex III 切出 8 子點（biometrics / critical_infrastructure / education / employment / essential_services / law_enforcement / migration_border / justice_democracy）
- [ ] 1.1.5 unit test：Annex IV 內若有子點也正確切分（驗 regex 不過擬合）

### 1.2 Neo4j encoding fix
- [ ] 1.2.1 `backend/app/rag/graph_store.py`：driver 創建時加 `encrypted=False, encoding="utf-8"`（如 driver 支援）；否則改 `unicodedata.normalize("NFC", text)` 再寫入
- [ ] 1.2.2 `upsert_*` 系列函式呼叫前加 `text = text.encode("utf-8", errors="strict").decode("utf-8")` 校驗（會 raise 而非 silent corrupt）
- [ ] 1.2.3 ingestion 端 `_clean()` 補 surrogate 檢查：發現 `0xD800-0xDFFF` codepoint → raise + log（防止繼續寫入髒資料）
- [ ] 1.2.4 unit test：寫入含 em-dash 的 title 後讀回為乾淨 UTF-8（無 surrogate）

### 1.3 Re-ingest 驗證
- [ ] 1.3.1 跑 `python scripts/ingest_knowledge.py`，確認 Annex 子點計數 ≥ 30（13 annex × 平均 3 子點）
- [ ] 1.3.2 Cypher 驗證：`MATCH (n) WHERE any(c IN [n.title, n.text] WHERE c =~ '.*[\udc00-\udfff].*') RETURN count(n)` = 0
- [ ] 1.3.3 Qdrant 驗證：scroll 5 個 annex chunk 確認 title 含 em-dash 原字元

---

## 2. Backend — Metadata 預處理（Lane B）

### 2.1 risk_domain_to_articles.json
- [ ] 2.1.1 LLM 起草：對 8 個 high-risk domain（biometrics, critical_infrastructure, education, employment, essential_services, law_enforcement, migration_border, justice_democracy）各起草 required_articles + concepts + rationale
- [ ] 2.1.2 人工 review + 修正（對照 EU AI Act 全文，特別是 Article 5 prohibitions + Annex III 子點）
- [ ] 2.1.3 schema 驗證：寫 `backend/tests/unit/test_metadata_schemas.py` 確認 JSON 結構合 design.md spec

### 2.2 obligations.json
- [ ] 2.2.1 LLM 起草：對前 30 個核心 article（Art 5, 6, 9, 10, 11, 12, 13, 14, 15, 16, 22, 26, 27, 29, 30, 50, 52, 53, 60, 61, 62, 63, 71, 72, 79, 86, 100, 102, 113）× 4 個 actor 起草 obligation entries
- [ ] 2.2.2 人工 review 分批進行（每天 ~5 article，含原文核對）
- [ ] 2.2.3 schema 驗證 + 覆蓋率報告（每 actor 至少 1 entry 的 article 數）
- [ ] 2.2.4 60% 覆蓋率即可 ship（design D 開放問題 4 決議）

### 2.3 legal_ontology.json v2
- [ ] 2.3.1 從現有 v1 起草 v2：每個 tech_term entry 補 `applicable_articles` + `confidence` + `annex_iii_subpoints`
- [ ] 2.3.2 人工 verify
- [ ] 2.3.3 keep v1 為 fallback；新模組讀 v2、找不到 fall back v1

### 2.4 legal_actors.json（open question）
- [ ] 2.4.1 決定要不要獨立檔案；若獨立則新增 + schema 驗證

---

## 3. Backend — Retriever 重構（Lane C，after Lane B 第一份 metadata）

### 3.1 metadata_store
- [ ] 3.1.1 新增 `backend/app/rag/metadata_store.py`：模組級 singleton，啟動時 load + cache 全部 metadata JSON
- [ ] 3.1.2 API：`required_articles(risk_domain) -> set[str]`、`obligations(article_id, actor) -> list[ObligationEntry]`、`ontology_lookup(tech_term) -> OntologyEntry | None`
- [ ] 3.1.3 unit test `test_metadata_store.py`：load / cache / 缺漏處理（F1）

### 3.2 graph_retriever
- [ ] 3.2.1 新增 `backend/app/rag/graph_retriever.py`：
  - `expand_from_articles(article_ids: set[str], hops: int = 1) -> list[ChunkRef]`
  - `articles_for_concept(concept: str) -> set[str]`
  - `articles_for_actor(actor: str) -> set[str]`
- [ ] 3.2.2 內部呼叫既有 `graph_store.query_*`；補 filter（D12 — text 為空或 < 20 字的 Concept 剔除）
- [ ] 3.2.3 加 `articles_for_risk_domain` 用 Neo4j relationship（若 metadata-derived 屬性已寫入）
- [ ] 3.2.4 unit test `test_graph_retriever.py`：對 fixture graph 驗各 helper

### 3.3 vector_reranker
- [ ] 3.3.1 新增 `backend/app/rag/vector_reranker.py`：
  - `rerank(query: str, candidate_chunk_ids: set[str], top_k: int = 15) -> list[LegalChunk]`
- [ ] 3.3.2 內部呼叫 Qdrant 加 `filter(chunk_id IN candidate_ids)`
- [ ] 3.3.3 hybrid（dense + sparse）保留；只是 search space 變小
- [ ] 3.3.4 unit test：candidate set 為空 / 1 / 多筆 各驗

### 3.4 hybrid_retriever refactor
- [ ] 3.4.1 `hybrid_search` 改為三段 orchestrator（呼叫上述三模組）
- [ ] 3.4.2 介面保持不變（callers 不動）
- [ ] 3.4.3 加 `selection_reason` 欄位到回傳的 LegalChunk
- [ ] 3.4.4 實作 fallback（D10）：rule + graph 集合 < 5 → 走原 hybrid_search

### 3.5 retriever.py 對齊
- [ ] 3.5.1 `_REQUIRED_ARTICLES` 改從 metadata_store 載入（保留 backward-compat 讀 `required_articles.json`）
- [ ] 3.5.2 `_generate_queries` 簡化（只給 vector_reranker 用，rule/graph 不需要 query 字串）
- [ ] 3.5.3 `RetrievalHardFailError` 條件改為「rule + graph 都空且 vector fallback 也空」
- [ ] 3.5.4 整合測試 `test_retrieval_pipeline.py`：跑完整三段；fallback 路徑

---

## 4. Backend — Agent / Pipeline 對齊（Lane D，after Lane C 介面 freeze）

### 4.1 Analyzer
- [ ] 4.1.1 改 `backend/app/prompts/analyzer.md`：補「Output English `name` + `description`, preserve original in `original_name`」
- [ ] 4.1.2 補 prompt：要求輸出 `legal_concepts: list[str]`（從固定 enum）+ `triggered_actors: list[str]`
- [ ] 4.1.3 改 `backend/app/services/analyzer.py`：SystemFeature TypedDict 補三欄位；parsing 對齊
- [ ] 4.1.4 unit test：中文輸入產出 ASCII name + original_name 保留
- [ ] 4.1.5 unit test：legal_concepts / triggered_actors 從 enum 集合中

### 4.2 Auditor
- [ ] 4.2.1 改 `backend/app/services/auditor.py`：input 從 `retrieval_results` 改為 `obligations_to_check`
- [ ] 4.2.2 helper 函式：把 retrieval_results 對應 article 拉 obligations.json entries
- [ ] 4.2.3 改 `backend/app/prompts/micro_audit.md`：input section 改為 obligation entries
- [ ] 4.2.4 ComplianceGap 加 `obligation_ids: list[str]`（引用具體 entry id）
- [ ] 4.2.5 fallback（F5）：article 缺 obligations 時用 article text 首段 + structlog warning
- [ ] 4.2.6 unit test：obligation entry 引用正確；缺 obligation 走 fallback

### 4.3 Frontend debug view 顯示 selection_reason
- [ ] 4.3.1 `src/types/debug.ts` `LegalChunk` 介面補 `selection_reason?: string`
- [ ] 4.3.2 `src/components/debug/ChunkCard.tsx` 加 chip 顯示 selection_reason（彩色 tag）
- [ ] 4.3.3 vitest 加 1 case 驗 selection_reason chip

---

## 5. 文件 / Migration

- [ ] 5.1 更新 `README.md`：metadata files 用途說明 + 重新 ingest 流程
- [ ] 5.2 [TODO.md](TODO.md)：本 proposal 啟動後將 rag-kb-alignment 段刪除
- [ ] 5.3 archive 前刪除 `backend/app/config/required_articles.json`（D14 — 驗收後）
- [ ] 5.4 archive 前刪除 `backend/app/services/retriever.py` 內 backward-compat 段（讀舊 json fallback）

---

## 6. 驗收

- [ ] 6.1 backend pytest ≥ 200 passing（含新增 + 重構測試；不含 pre-existing test_config drift）
- [ ] 6.2 重新 ingest → Annex 子點數 ≥ 30；Neo4j surrogate 計數 = 0
- [ ] 6.3 跑 [tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md)（中文）→ pipeline 不 hard-fail；產出含 8+ retrieval chunks 每 high-risk feature
- [ ] 6.4 寫 `tests/fixtures/e2e-test-spec-en.md`（英文版翻譯）→ 召回率 ≥ 中文版 95%
- [ ] 6.5 ComplianceGap 抽樣 5 條：每條都引用 ≥ 1 條 obligation entry id
- [ ] 6.6 `/jobs/{id}` debug view 看到每個 chunk 的 selection_reason chip
- [ ] 6.7 frontend-phase1 task 11.4 三個子項全綠：
  - [ ] 完成後 `/jobs/{id}` 顯示 4 agent + retrieval + messages
  - [ ] 進行中 `/jobs/{id}` 即時更新
  - [ ] 結果頁匯出 PDF 中文渲染正常
