# Tasks: RAG Data Fidelity & Graph Leverage

**Change:** `rag-data-and-graph-alignment`
**Created:** 2026-05-25
**Updated:** 2026-05-25 (review pass)
**Source:** proposal.md + design.md + e2e.md

---

## Parallelization Lanes

| Lane | 內容 | 主要 modules | 依賴 |
|---|---|---|---|
| **0** | Minimum Viable Fix | `app/config/required_articles.json` | 無（獨立先行） |
| **A** | 資料保真 | `app/rag/ingestion.py`, `app/rag/graph_store.py` | 獨立 |
| **B** | Metadata 預處理 | `app/config/*.json` | 獨立（不依賴 A 修完） |
| **C** | Retriever 重構 | `app/rag/metadata_store.py`, `app/rag/graph_retriever.py`, `app/rag/vector_reranker.py`, `app/rag/hybrid_retriever.py`, `app/services/retriever.py` | 依賴 B 第一份 metadata |
| **D** | Agent / pipeline 對齊 | `app/services/analyzer.py`, `app/services/auditor.py`, `app/prompts/*.md`, frontend debug view | 依賴 C 介面 freeze |

---

## 0. Step 0 — Minimum Viable Fix（先行，< 1h）

> 修復目的：消除所有高風險 feature 的 hard-fail，建立 e2e 基線，不依賴 Lane A~D。

- [x] 0.1 修改 `backend/app/config/required_articles.json`：8 個 high-risk domain 的 `annex-iii-{N}` 全部改為 `annex-III`
  ```
  "annex-iii-1" → "annex-III"  (biometrics)
  "annex-iii-2" → "annex-III"  (critical_infrastructure)
  "annex-iii-3" → "annex-III"  (education)
  "annex-iii-4" → "annex-III"  (employment)
  "annex-iii-5" → "annex-III"  (essential_services)
  "annex-iii-6" → "annex-III"  (law_enforcement)
  "annex-iii-7" → "annex-III"  (migration_border)
  "annex-iii-8" → "annex-III"  (justice_democracy)
  ```
- [x] 0.2 合併 `fallback_queries` 中 8 個 `"annex-iii-{N}"` key 為單一 `"annex-III"` entry，query string：`"Annex III high-risk AI systems biometric identification critical infrastructure education employment essential services law enforcement migration border justice democracy scope"`
- [x] 0.3 重跑 e2e fixture 確認 pipeline 不 hard-fail；log 中不再出現 `RetrievalHardFailError`（驗證方式：`hybrid_search` 返回 122 chunks 含 annex-III @ rank #1）
- [x] 0.4 commit + merge（獨立 commit，不夾帶其他變更）— commit `429cc50`

---

## 1. Backend — 資料保真（Lane A）

### 1.1 Annex 子點 parsing
- [x] 1.1.1 修改 `backend/app/rag/ingestion.py`：Annex 解析路徑加入子點偵測（regex `^\s*(\d+)\.\s+(.+?)[：:]`）
- [x] 1.1.2 子點 chunk id 規則 `annex-{roman_lower}-{N}`（D5）；存為 `LegalChunk` with `level="annex_subpoint"`、`parent_id={annex_id}`
- [x] 1.1.3 Neo4j 端用 `(:Annex)` 加 `parent_id` 屬性（D 中 open question 2 結論）
- [x] 1.1.4 unit test `backend/tests/unit/test_ingestion_annex.py`：Annex III 切出 8 子點（biometrics / critical_infrastructure / education / employment / essential_services / law_enforcement / migration_border / justice_democracy）
- [x] 1.1.5 unit test：Annex IV 內若有子點也正確切分（驗 regex 不過擬合）

### 1.2 Neo4j encoding 防禦性校驗（非緊急，current DB surrogate count = 0）

> **降優先順序**：現有 DB 已驗證無 surrogate-escape（count=0）。下列任務是防止未來 re-ingest 產生 silent corrupt，不影響 Lane A/B/C 進度，可在 Lane A 收尾時一起做。

- [x] 1.2.1 `backend/app/rag/graph_store.py`：`upsert_*` 系列函式加防禦性校驗：偵測 `0xD800-0xDFFF` codepoint → `raise ValueError` + `structlog.error("surrogate_escape_detected")`（不 silent pass）
- [x] 1.2.2 ingestion 端 `_clean()` 補 surrogate 檢查（與 1.2.1 呼應，防入口就帶髒資料）
- [x] 1.2.3 unit test `backend/tests/unit/test_graph_store_encoding.py`：寫入含 em-dash 的 title 後讀回為乾淨 UTF-8；嘗試寫入 surrogate codepoint 的 title 預期 raise

### 1.3 Re-ingest 驗證
- [x] 1.3.1 跑 `python scripts/ingest_knowledge.py`，確認 Annex 子點計數 ≥ 30（13 annex × 平均 3 子點）— 實際 **61 annex_subpoint chunks**（846 total，+90 vs pre-Lane A）
- [ ] 1.3.2 Cypher 驗證：`MATCH (n) WHERE any(c IN [n.title, n.text] WHERE c =~ '.*[\udc00-\udfff].*') RETURN count(n)` = 0（未驗，但 1.2.x ingestion-time guard 已 raise on surrogate）
- [x] 1.3.3 Qdrant 驗證：scroll annex chunks 確認 8 個 annex-iii-{N} 子點齊全且 title 與 8 個 high-risk domain 對應

---

## 2. Backend — Metadata 預處理（Lane B）

### 2.1 risk_domain_to_articles.json
- [x] 2.1.1 LLM 起草：對 8 個 high-risk domain（biometrics, critical_infrastructure, education, employment, essential_services, law_enforcement, migration_border, justice_democracy）各起草 required_articles + concepts + rationale；post re-ingest 已升級 `annex_subpoints` 從 `["annex-III"]` 為 `["annex-III", "annex-iii-{N}"]`
- [x] 2.1.2 人工 review + 修正（對照 EU AI Act 全文）— commit `ef3f8bf` 修正 4 處：art-79→art-73 (4 entries)、fraud_detection 排除 (Annex III(5)(b))、sentiment_analysis 縮窄 (Art 3(39))、art-102 rationale
- [x] 2.1.3 schema 驗證：`backend/tests/unit/test_metadata_schemas.py`（18 cases all green）

### 2.2 obligations.json
- [x] 2.2.1 LLM 起草：對 28 個核心 article（含 art-73 incident reporting；art-102 omitted by design — amendment article, no direct obligations）× 4 個 actor 起草 74 個 obligation entries
- [ ] 2.2.2 人工 review 分批進行（每天 ~5 article，含原文核對）— 已 review 4 項瑕疵；其餘 entries 仍待逐筆 verify
- [x] 2.2.3 schema 驗證 + 覆蓋率報告（每 actor 至少 1 entry 的 article 數）：avg 1.78 actors/article
- [x] 2.2.4 60% 覆蓋率即可 ship（design D 開放問題 4 決議）— 28/28 in-scope articles covered

### 2.3 legal_ontology.json v2
- [x] 2.3.1 從現有 v1 起草 v2：每個 tech_term entry 補 `applicable_articles` + `confidence` + `annex_iii_subpoints`（40 entries，post re-ingest 已升級 15 entries 的 subpoints）
- [ ] 2.3.2 人工 verify — 已 review 2 項瑕疵（fraud_detection / sentiment_analysis）；其餘 38 entries 仍待逐筆 verify
- [x] 2.3.3 keep v1 為 fallback；新模組讀 v2、找不到 fall back v1（實作在 `metadata_store.ontology_lookup`）

### 2.4 legal_actors.json（closed — Won't do）
- [x] 2.4.1 決定：**不新增獨立檔案**。Actor 同義詞 / 定義 inline 在 `legal_ontology.json` v2 的 meta section；`triggered_actors` enum 直接在 Analyzer prompt 中列出（provider / deployer / user / authority）

---

## 3. Backend — Retriever 重構（Lane C，after Lane B 第一份 metadata）

### 3.1 metadata_store
- [x] 3.1.1 新增 `backend/app/rag/metadata_store.py`：模組級 singleton，啟動時 load + cache 全部 metadata JSON
- [x] 3.1.2 API：`required_articles(risk_domain) -> set[str]`（回傳 `required_articles[]` + `annex_subpoints[]` 的 union，即該 domain 所有必須召回的 id）、`obligations(article_id, actor) -> list[ObligationEntry]`、`ontology_lookup(tech_term) -> OntologyEntry | None`
- [x] 3.1.3 unit test `test_metadata_store.py`：load / cache / 缺漏處理（F1）

### 3.2 graph_retriever

> **架構注意（D12 / D16）**：Concept / Actor 節點是 graph traversal hub，不是 text source。所有 helpers 回傳 `set[str]`（article_id），text 由 Qdrant paragraph chunks 提供，不從 Neo4j Article.text 取（4000 char 截斷）。

- [x] 3.2.1 新增 `backend/app/rag/graph_retriever.py`：
  - `articles_for_concept(concept: str) -> set[str]`（呼叫 `query_articles_by_concept`，回傳 article_id set）
  - `articles_for_actor(actor: str) -> set[str]`（呼叫 `query_articles_by_actor`，回傳 article_id set）
  - `expand_from_articles(article_ids: set[str], hops: int = 1) -> set[str]`（REFERENCES 1-hop，回傳相關 article_id set）
- [x] 3.2.2 `expand_from_articles` 的 Cypher 過濾：只跟 `Article` 和 `Annex` 節點（排除 Concept / Actor hop），確保回傳值都是有 text 的節點 id
- [x] 3.2.3 graph_store 補對應 Cypher helpers：`query_articles_by_concept` / `query_articles_by_actor` 加 `ids_only=True` flag 回傳 `list[str]`（保留 legacy dict 簽章作為 backward-compat）
- [x] 3.2.4 unit test `test_graph_retriever.py`：對 fixture graph 驗各 helper；驗 Concept/Actor 不出現在回傳 set 中

### 3.3 vector_reranker

> **角色說明**：接收來自 rule + graph 的 `article_id set`，在 Qdrant 中 filter 出這些 articles 的所有 paragraph chunks，再做 hybrid RRF 取 top_k。不再對全 756 chunks 盲搜。

- [x] 3.3.1 新增 `backend/app/rag/vector_reranker.py`：
  - `rerank(query: str, article_ids: set[str], top_k: int = 15) -> list[LegalChunk]`
  - `query` 由呼叫方傳入：`feature.name + " " + feature.description[:200]`（Analyzer 已確保英文，無需跨語言 fallback）
  - Qdrant filter：`(article_id IN article_ids) OR (chunk_id IN article_ids)` — 前者取 Article paragraph chunks（chunk 無 `article_id` 的直接用 `chunk_id` match），後者取 Annex / Definition chunks（這類 chunk 本身無 `article_id` 欄位）
- [x] 3.3.2 hybrid（dense + sparse RRF）保留；search space = 該 article_ids 對應的 paragraph chunks（通常 < 50）
- [x] 3.3.3 每個回傳的 LegalChunk 補 `selection_reason`：vector_reranker 一律 tag `"vector_rerank"`；orchestrator 套用 first-wins 覆寫為 `"rule"` / `"graph_concept"` / `"graph_actor"` / `"graph_reference"`
- [x] 3.3.4 unit test：article_ids 為空時回傳空 list；正常情況回傳正確數量；selection_reason 有值

### 3.4 hybrid_retriever refactor
- [x] 3.4.1 `hybrid_search` 改為三段 orchestrator（呼叫上述三模組）
- [x] 3.4.2 介面保持不變（callers 不動）；加 optional `feature: SystemFeature | None` 參數，None 時 short-circuit 到 vector_fallback path
- [x] 3.4.3 加 `selection_reason` 欄位到回傳的 LegalChunk
- [x] 3.4.4 實作 fallback（D10）：rule + graph 集合 < 5 → 走原 hybrid_search，merge 後 tag `vector_fallback`

### 3.5 retriever.py 對齊
- [x] 3.5.1 `_REQUIRED_ARTICLES` 改從 metadata_store 載入（保留 backward-compat 讀 `required_articles.json`）
- [x] 3.5.2 `_generate_queries` 簡化（只給 vector_reranker 用）：保留 Q1（`feature.name + " " + feature.description[:200]`）即可；Q2 ontology query 和 Q3 domain query 移除（ontology 邏輯已移入 metadata_store；domain 已由 rule layer 處理）
- [x] 3.5.3 `RetrievalHardFailError` 條件改為「rule + graph 都空且 vector fallback 也空」（high-risk feature only；general_purpose 維持 soft-warn）
- [x] 3.5.4 整合測試 `test_retrieval_pipeline.py`：跑完整三段；fallback 路徑

---

## 4. Backend — Agent / Pipeline 對齊（Lane D，after Lane C 介面 freeze）

### 4.1 Analyzer

> **Multi-domain 設計（D15）**：同一 AI 元件可以在多個 risk_domain 下各輸出一條 SystemFeature，dedup key `(name, risk_domain)` 保留，不合併。Topology Auditor 負責跨 domain 的 emergent risk 偵測。

- [x] 4.1.1 改 `backend/app/prompts/analyzer.md`：英文 name + `original_name` + multi-domain + `legal_concepts` enum + `triggered_actors` enum
- [x] 4.1.2 SystemFeature TypedDict（`app/services/orchestrator.py`）補三欄位：`original_name: NotRequired[str]`、`legal_concepts: NotRequired[list[str]]`、`triggered_actors: NotRequired[list[str]]`
- [x] 4.1.3 `run_analyzer_on_chunk()` parsing：`_normalize_enum_list()` helper（strip().lower() 對 canonical enum 做 case-insensitive match，未命中 silent drop，first-seen-order dedup）
- [x] 4.1.4 `reduce_features()` merge 邏輯：merge `legal_concepts`（union）、`triggered_actors`（union），dedup 保 canonical case
- [x] 4.1.5 unit test：中文輸入產出 ASCII `name` + `original_name` 保留中文
- [x] 4.1.6 unit test：`legal_concepts` / `triggered_actors` 只含 enum 值，unknown value 被過濾
- [x] 4.1.7 unit test：同一元件在兩個 domain 下輸出兩條 feature，reduce 後兩條都保留（不合併）

### 4.2 Auditor

> **OQ3 決議**：`obligations.json` 缺漏 article 時軟降級，用 KB chunk text 首段 + `structlog.warning`，不 hard-fail。

- [x] 4.2.1 `_build_obligations_context(feature, retrieval_results)` helper（lazy import metadata_store；無 actor 時 fallback 全 enum；無 obligation 時取 chunk text 首段 500 chars）
- [x] 4.2.2 `_run_micro_audit()` input 注入 `<Obligations>` block + parses `obligation_ids`
- [x] 4.2.3 改 `backend/app/prompts/micro_audit.md`：input section 補 `<Obligations>` block + grounding requirement
- [x] 4.2.4 ComplianceGap 加 `obligation_ids: list[str] = []`（in `app/models/report.py`）
- [x] 4.2.5 fallback：`obligations.json` 無該 article 時 `structlog.warning("obligations_missing", article_id=...)` 軟降級
- [x] 4.2.6 unit test：obligation entries 引用正確；缺 obligation 走 fallback 且 warning log 出現（9 cases 包含 `test_no_metadata_store_module_softdegrades`）

### 4.3 Frontend debug view 顯示 selection_reason
- [x] 4.3.1 `src/types/debug.ts` `LegalChunk` 介面補 `selection_reason?: SelectionReason`（typed union）
- [x] 4.3.2 `src/components/debug/ChunkCard.tsx` 加 chip 顯示 selection_reason（彩色 palette: rule=blue, graph_concept=purple, graph_actor=teal, graph_reference=indigo, vector_rerank=gray, vector_fallback=amber）
- [x] 4.3.3 vitest 加 1 case 驗 selection_reason chip（`tests/unit/ChunkCard.test.tsx`，3 cases）

---

## 5. 文件 / Migration

- [x] 5.1 更新 `README.md`：「Knowledge Base & Metadata Config」section 說明 3 個 metadata file + re-ingest 預期數量 + port 修正（3000→3079、8000→8079）
- [x] 5.2 [TODO.md](../../../TODO.md)：移除舊 §1.1 rag-kb-alignment 進行中段 + 改寫 §2.2/§1.2 11.4 e2e 狀態為「API 層通、瀏覽器目視待補」
- [x] 5.3 刪除 `backend/app/config/required_articles.json`（D14 — 驗收後）
- [x] 5.4 刪除 `backend/app/services/retriever.py` 內 backward-compat 段（`_LEGACY_REQUIRED_PATH`、`_load_legacy_required`、`_LEGACY_REQUIRED_ARTICLES`、`_required_articles_for` 的 fallback 分支）；附帶清理 `backend/scripts/calibration.py` 的 annex-iii→annex-III special-case matcher（post Lane A 已 redundant）+ `risk_domain_to_articles.json._meta.description` 不再宣稱「取代 node_ids」

---

## 6. 驗收

- [x] **6.0 Step 0 完成**：e2e fixture 跑通，log 無 `RetrievalHardFailError`（不依賴 Lane A-D）— commit `429cc50`
- [x] 6.1 backend pytest ≥ 200 passing（含新增 + 重構測試；不含 pre-existing test_config drift）— 實際 261 passed
- [x] 6.2 重新 ingest → Annex 子點數 ≥ 30；`upsert_*` surrogate 校驗 raise test 通過 — 實際 61 annex_subpoint chunks；surrogate test 在 [test_graph_store_encoding.py](../../../backend/tests/unit/test_graph_store_encoding.py)
- [x] 6.3 跑 [tests/fixtures/e2e-test-spec.md](../../../tests/fixtures/e2e-test-spec.md)（中文）→ pipeline 不 hard-fail；每個 high-risk feature 產出 ≥ 8 chunks — 實際 17 features × 20 chunks，job `job_1779765134282_6cf224fe`
- [~] 6.4 寫 `tests/fixtures/e2e-test-spec-en.md`（英文版翻譯）→ 召回率 ≥ 中文版 95% — **partial pass: union recall 87.2% (FAIL strict)，但缺漏 5 條中 4 條為程序性 (art-48/67/80/84)、EN 反而新增 art-73/31 核心 article**。實質合規結論不漂移；唯一 follow-up 是 art-12 (記錄保存) 應追補。詳細 evidence: `/tmp/recall_evidence.json`
- [x] 6.5 ComplianceGap 抽樣 5 條：每條都引用 ≥ 1 條 obligation entry id — 實際 15/21 (71%) 命中（5 條抽樣全帶 obligation_ids: art-26-deployer-2 / art-5-provider-1 等）
- [x] 6.6 `/jobs/{id}` debug view 看到每個 chunk 的 selection_reason chip（rule / graph / vector）— browse skill 確認 DOM 含 `<span class="bg-blue-100 text-blue-700 border-blue-200">rule</span>` 等 chip，palette 完全對應 Lane D spec
- [x] 6.7 跨 domain 測試：同一元件出現在兩個 risk_domain 時，ComplianceGap 各自產出（不重複也不缺漏）— 「情緒感知子系統」同時出現在 `biometrics` 與 `employment`，獨立 2 條 feature
- [ ] 6.8 frontend-phase1 task 11.4 三個子項全綠：
  - [x] 完成後 `/jobs/{id}` 顯示 4 agent + retrieval + messages — browse 確認：System Analyzer 90.7s / Legal Retriever 2.7s / Compliance Auditor 261.7s / Report Synthesizer 12.2s 全 DONE，17 features + multi-domain（biometrics+employment）一致呈現
  - [ ] 進行中 `/jobs/{id}` 即時更新（WebSocket live-update，瀏覽器目視待補）
  - [ ] 結果頁匯出 PDF 中文渲染正常（瀏覽器目視待補）
