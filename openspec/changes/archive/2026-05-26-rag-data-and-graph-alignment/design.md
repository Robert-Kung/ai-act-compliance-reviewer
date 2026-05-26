# Design: RAG Data Fidelity & Graph Leverage

**Change:** `rag-data-and-graph-alignment`
**Created:** 2026-05-25
**Status:** Review Complete (2026-05-25)

---

## Context

`frontend-phase1` 11.4 真實 e2e 試跑暴露的問題不只是「修一個 bug」就完。`required_articles.json` 列了 KB 沒有的 id 只是症狀，根因是**目前架構把法規領域當 unstructured corpus 在做 vector RAG**。EU AI Act 是高度結構化的法規（13 chapter / 113 article / 13 annex / 180 recital，每個 article 都有清楚的義務承擔者和條件），不該靠 embedding 猜「Article 13 跟你的 chatbot 有什麼關係」。

本 proposal 在不引入 Microsoft GraphRAG 大套件的前提下，把現有 Neo4j schema（7 種 node / 6 種 edge）用滿，並用結構化 metadata 取代 vector-first 召回策略。

---

## Goals / Non-Goals

**Goals：**
- 修補 KB 資料保真（Annex 子點、id 規則、Neo4j 編碼）
- 用既有 graph schema 做 metadata-driven 召回
- 法規 deterministic 部分（risk_domain → article / actor → obligation）改 rule-based，vector 退居 rerank
- Analyzer / Auditor / Debug view 跟著對齊 structured pipeline
- 11.4 真實文件 e2e 跑通

**Non-Goals：**
- 引入 Microsoft GraphRAG library 或其他大型 RAG framework
- KB 從 Qdrant 換到 pgvector 或其他 vector store
- 多語言 KB（中文版 EU AI Act）
- 把 Auditor 完全改成 deterministic（保留 LLM 語境判斷能力）
- Phase 2 預留的 KB exploration UI、Job 歷史列表等前端事項

---

## Decisions

| # | 決定 | 選擇 | 理由 |
|---|---|---|---|
| D1 | GraphRAG 路線 | **用滿現有 Neo4j schema**（不引入 Microsoft GraphRAG library） | EU AI Act 已結構化，community detection overkill；現有 schema 已支撐 metadata-driven 召回 |
| D2 | Retrieval 主軸 | **Metadata-first**（rule → graph → vector rerank） | 法規 deterministic；vector 猜法源不可靠；可解釋性是法律應用的硬要求 |
| D3 | Metadata 來源 | **LLM 起草 + 人工 verify** 寫入 `obligations.json` / `risk_domain_to_articles.json` | 完全人工太貴、純 LLM 有幻覺；hybrid 平衡 |
| D4 | `required_articles.json` 命運 | **退役**，由 `risk_domain_to_articles.json` + graph derive 取代 | 硬編碼 node_id 與 KB 演進脫鉤；改用 metadata-driven |
| D5 | Annex 子點 id 規則 | `annex-{lower_roman}-{N}`（如 `annex-iii-1`） | 與 metadata 對齊；前向相容 `frontend-phase1` 前 `required_articles.json` 的命名 |
| D6 | Analyzer 輸出語言 | `name` / `description` 強制英文，`original_name` 保留原語 | Retrieval 語言統一；前端仍可顯示原語對使用者友善 |
| D7 | Auditor 改造程度 | LLM input 從 free-text chunks 改為 structured `obligations: {actor, requirement, source}` list | 保留 LLM 推理能力；輸入結構化讓推理更精準 |
| D8 | `hybrid_retriever.py` 命運 | **重構為 orchestrator**，不刪 | 既有測試 / WebSocket 訊息流量依賴；內部 pipeline 改三段式即可 |
| D9 | Vector rerank scope | 在「rule + graph 篩出的 bounded set」內 rerank（< 50 chunks） | 不再對全 KB 撈；速度提升 + 結果可控 |
| D10 | Fallback 機制 | rule + graph 集合 < 5 chunks 時 fall back 到全 KB vector | 防止 metadata 漏覆蓋情境完全失召 |
| D11 | Neo4j encoding | **防禦性驗證，非緊急 bug fix**。現有 DB surrogate count = 0（已驗證）。`upsert_*` 加校驗：detect `0xD800-0xDFFF` → raise + log，不 silent corrupt | 防止未來 re-ingest 引入髒資料；不改 driver 參數（無 API 支援） |
| D12 | Concept / Actor node 定位 | **graph traversal hub，不是 text source**。`id=NULL`、`text=NULL` 是正確設計。`query_articles_by_concept` / `query_articles_by_actor` 回傳 `set[article_id]`，text 由 Qdrant 提供 | 不為 Concept/Actor 加 text；不修改 Neo4j schema |
| D13 | obligations.json 結構 | `{article_id: {actor: [obligation entries]}, ...}` with each entry having `{summary, source_text, conditions}` | 平衡可讀性 + Auditor 引用便利性 |
| D14 | Migration 策略 | 新 metadata 上線後 keep `required_articles.json` 一個 sprint 作為 fallback；驗證後刪除 | 漸進切換，降風險 |
| D15 | Analyzer multi-domain 輸出 | **同一系統元件可輸出多條 SystemFeature（不同 risk_domain）**，dedup key `(name.lower(), risk_domain)` 保留，不合併跨 domain entries | 「人臉識別用於執法」應同時在 `biometrics` + `law_enforcement` 各產出一條 |
| D16 | graph_retriever 回傳型別 | helpers 回傳 `set[str]`（article_id），不含 text。text 統一由 Qdrant paragraph chunks 提供 | Neo4j Article.text 截斷 4000 chars；Qdrant paragraph chunks 完整覆蓋（art-9 有 11 段合計 4086 chars） |
| D17 | Retriever 無新 LLM 呼叫 | Retriever 整個 pipeline（rule → graph → vector rerank）**零新 LLM call**；所有路由決策為 rule-based 或 graph-based | LLM 職責邊界：Analyzer（文件理解）和 Auditor（gap analysis）；Retriever 的「智能」來自 knowledge graph |

---

## 6 大層次定義

### 0. Step 0 — Minimum Viable Fix（pre-Lane）

[backend/app/config/required_articles.json](backend/app/config/required_articles.json) 中所有 `annex-iii-{N}` 改為 `annex-III`（大寫、無子點）。這是 e2e hard-fail 的直接死因，修復後 coverage check 可通過。

```json
"annex-iii-1" → "annex-III"   // biometrics
"annex-iii-2" → "annex-III"   // critical_infrastructure
...（所有 8 個 domain 同步修改）
```

此 commit 獨立合入，無需其他 Lane 的工作。`required_articles.json` 本身在 Sprint 3 驗收後整體退役。

### 1. 資料層（Data）

**現有檔案異動：**
- [backend/data/eu_ai_act/eu_ai_act_oj.xhtml](backend/data/eu_ai_act/eu_ai_act_oj.xhtml) — 不動，仍是 source of truth
- [backend/app/config/required_articles.json](backend/app/config/required_articles.json) — Step 0 先修 annex ID；Sprint 3 後整體退役

**新增檔案：**
```
backend/app/config/
├── risk_domain_to_articles.json    ← Annex III 8 domain × required articles 對照
├── obligations.json                 ← article × actor 義務 matrix
├── legal_ontology.json (v2)         ← 取代舊 ad-hoc map；structured
└── legal_actors.json                ← provider / deployer / authority / user 定義 + 同義詞
```

**`risk_domain_to_articles.json` schema：**
```json
{
  "biometrics": {
    "required_articles": ["art-5", "art-9", "art-10", "art-13", "art-14"],
    "annex_subpoints": ["annex-iii-1"],
    "concepts": ["Biometric Identification", "Remote Biometric Identification"],
    "rationale": "Art 5 prohibited uses, Art 9 risk management, Art 10 data governance..."
  },
  ...
}
```

**`obligations.json` schema：**
```json
{
  "art-13": {
    "provider": [
      {
        "id": "art-13-p-1",
        "summary": "Design transparent AI systems with information enabling deployers to interpret outputs",
        "source_text": "High-risk AI systems shall be designed and developed in such a way to ensure that...",
        "conditions": ["high-risk classification per Article 6"],
        "verifies": ["model_card_present", "user_documentation_present"]
      }
    ],
    "deployer": [...],
    "user": [...]
  },
  ...
}
```

**`legal_ontology.json` v2 schema：**
```json
{
  "tech_to_legal": {
    "voice_recognition": {
      "legal_terms": ["voice biometric", "speech-based identification"],
      "applicable_articles": ["art-13", "art-50"],
      "confidence": 0.9,
      "annex_iii_subpoints": ["annex-iii-1"]
    },
    ...
  }
}
```

**Ingestion 子點 parsing（[backend/app/rag/ingestion.py](backend/app/rag/ingestion.py)）：**
- Annex III 內 regex `^\s*(\d+)\.\s+(.+?):` 切 8 個子點
- 每個子點存為獨立 LegalChunk，`chunk_id = f"annex-{roman_lower}-{num}"`
- Neo4j 加 `(:AnnexSubpoint)` node 或重用 `(:Annex)` 加 `parent_id` 屬性

### 2. 架構層（Architecture）

**改動前：**
```
Retriever
└── hybrid_search(query)
    ├── _hybrid_vector_search → Qdrant (RRF dense+sparse)
    └── _graph_expand (2-hop, automatic)
```

**改動後：**
```
Retriever (3-layer metadata-first)
├── metadata_store.lookup(feature) → baseline article_id set [Rule layer]
├── graph_retriever.expand(article_ids, feature) → enriched chunk set [Graph layer]
│   ├── query_articles_by_concept(legal_concepts)
│   ├── query_articles_by_actor(triggered_actors)
│   └── query_related_nodes (filtered: text len ≥ 20)
└── vector_reranker.rerank(query, candidate_chunks) → top_k chunks [Vector rerank]
    └── (if |candidates| < 5): fall back to original hybrid_search
```

### 3. 流程層（Process / Pipeline）

**Per-feature retrieval flow：**

```
SystemFeature(name, risk_domain, capabilities, legal_concepts, ...)
   │
   ▼
[1] Rule layer
   │  metadata_store.required_articles(risk_domain)
   │  → ["art-13", "art-14", "annex-iii-4"]
   ▼
[2] Graph layer
   │  for concept in feature.legal_concepts:
   │      articles += query_articles_by_concept(concept)
   │  for actor in feature.triggered_actors:
   │      articles += query_articles_by_actor(actor)
   │  for art_id in articles:
   │      chunks += query_related_nodes(art_id, hops=1, filter_empty=True)
   │  → ~30-40 candidate chunks
   ▼
[3] Vector rerank
   │  candidate_ids = {c.chunk_id for c in chunks}
   │  filter = Qdrant.filter(chunk_id IN candidate_ids)
   │  hybrid_search(query, filter=filter, top_k=15)
   │  → top 15 chunks with rerank scores
   ▼
LegalChunk[] (each with selection_reason ∈ {rule, graph_concept, graph_actor, graph_reference, vector_rerank})
```

### 4. Agent 層

**Analyzer（[backend/app/services/analyzer.py](backend/app/services/analyzer.py) + [backend/app/prompts/analyzer.md](backend/app/prompts/analyzer.md)）：**
- Prompt 加：「Output `name` and `description` in English regardless of input language. Preserve the original-language name in `original_name`.」
- Prompt 加：「Output `legal_concepts: list[str]` from `{Biometric Identification, Emotion Recognition, ...}` enumeration」（neo4j Concept node names 的 subset）
- Prompt 加：「Output `triggered_actors: list[str]` from `{provider, deployer, user, authority}` enumeration」（neo4j Actor node names 的 subset）
- Prompt 加：「**A single AI component may appear under multiple `risk_domain` values if it genuinely spans multiple Annex III categories. Output one JSON object per domain.**」
- SystemFeature TypedDict 新增 `original_name: str`、`legal_concepts: list[str]`、`triggered_actors: list[str]`
- `reduce_features()` dedup key `(name.lower(), risk_domain)` 保留不變，跨 domain 的同名 feature 不合併

**Retriever（[backend/app/services/retriever.py](backend/app/services/retriever.py)）：**
- `_generate_queries` 改為三段 pipeline orchestrator（呼叫 metadata_store / graph_retriever / vector_reranker）
- `_REQUIRED_ARTICLES` 改為從 `risk_domain_to_articles.json` 載入
- 保留 `RetrievalHardFailError` 但 hard-fail 條件改為「rule layer 沒拿到任何 article 且 graph fallback 也空」
- **零新 LLM 呼叫**：graph / rule 決策全部 deterministic；`legal_concepts` + `triggered_actors` 來自 Analyzer 輸出，不在 Retriever 裡打 LLM

**Auditor（[backend/app/services/auditor.py](backend/app/services/auditor.py)）：**
- LLM input 從 `retrieval_results: dict[str, list[LegalChunk]]` 改為 `obligations_to_check: list[ObligationEntry]`
- 每個 ObligationEntry 來自 `obligations.json` 對應條目
- LLM 任務從「判斷文件是否符合 retrieved chunks」改為「判斷文件是否實作了 obligation entry 列出的具體要求」
- 輸出每個 ComplianceGap 引用 ≥ 1 條 obligation entry id

**Synthesizer / Report Synthesizer：** 不改

### 5. 模組層（Module）

**新增：**
- `backend/app/rag/metadata_store.py` — 載入 + cache + query API
- `backend/app/rag/graph_retriever.py` — 純 graph query，helpers 回傳 `set[str]`（article_id），不含 text
- `backend/app/rag/vector_reranker.py` — bounded vector rerank（接收 article_ids，在 Qdrant paragraph chunks 中 filter + RRF）

**Refactor：**
- `backend/app/rag/hybrid_retriever.py` — `hybrid_search` 改為三段 orchestrator
- `backend/app/services/retriever.py` — `_generate_queries` 簡化（query 生成集中到 vector_reranker）
- `backend/app/rag/ingestion.py` — Annex 子點 parsing、編碼校驗
- `backend/app/rag/graph_store.py` — driver encoding 設定 + 新 query helpers
- `backend/app/services/auditor.py` — prompt + input 結構改造
- `backend/app/services/analyzer.py` — schema 補欄位 + prompt 改

**測試：**
- `backend/tests/unit/test_metadata_store.py`（新）
- `backend/tests/unit/test_graph_retriever.py`（新）
- `backend/tests/integration/test_retrieval_pipeline.py`（新 — 三段式整合）
- `backend/tests/unit/test_ingestion_annex.py`（新 — Annex 子點 parsing）
- 既有 `test_retriever.py` / `test_auditor.py` / `test_analyzer.py` 更新

### 6. 搜尋方式（Search method）

| 層 | 機制 | 何時用 | 輸出 |
|---|---|---|---|
| Rule | metadata file lookup | 永遠先跑 | baseline article id set（5-10 個） |
| Graph (concept) | `query_articles_by_concept` | 永遠 | 加 5-15 個 article id |
| Graph (actor) | `query_articles_by_actor` | feature 有 triggered_actors 時 | 加 0-10 個 article id |
| Graph (reference) | `query_related_nodes(hops=1)` | 永遠（從 rule + concept 結果擴） | 加 paragraph / definition node |
| Vector rerank | Qdrant `filter` 限定 candidate set | 永遠最後一步 | top 15 chunks 帶 rerank score |
| Fallback | 原 `hybrid_search` 無 filter | rule + graph 集合 < 5 chunks | top 15 chunks (full KB) |

---

## Failure Modes

| Mode | 場景 | 處理 |
|---|---|---|
| F1 | metadata file 缺漏一個 risk_domain | metadata_store 回傳空集合 → 走 fallback；structlog warning |
| F2 | graph 查詢 Neo4j 連不上 | graph_retriever 回傳空 → 走 fallback；不阻塞 |
| F3 | vector_reranker 沒拿到 candidates（rule + graph 都空） | 自動 fallback 到 full KB hybrid_search |
| F4 | Annex 子點 parsing regex 不 match | structlog warning，保留 chapter-level 為 fallback；ingestion 不 fail |
| F5 | obligations.json 對某 article 缺漏 | Auditor 改用 article-level summary（從 KB chunk text 取首段）；structlog warning |
| F6 | Analyzer 對中文輸入仍輸出中文（prompt 失效） | Retriever 偵測非 ASCII name → fall back 到 vector-only path；structlog warning |

---

## Migration / Rollout

0. **Step 0（即時，< 1h）：**
   - `required_articles.json` 所有 `annex-iii-{N}` → `annex-III`，獨立 commit 合入
   - 重跑 e2e 確認 hard-fail 消除，建立可驗收基線
1. **Sprint 1（Lane A + B 平行）：**
   - Lane A: Annex 子點 parsing + `upsert_*` 防禦性 encoding 校驗 + ingest 重跑
   - Lane B: `risk_domain_to_articles.json` 起草 + 人工 review（3-4 天）
2. **Sprint 1.5：** `metadata_store.py` + `graph_retriever.py` 寫好，unit test 綠
3. **Sprint 2（Lane C + B 並行）：**
   - Lane C: hybrid_retriever refactor 為 orchestrator（三段式 rule→graph→vector）
   - Lane B: `obligations.json` 起草 + 人工 review（5-7 天，可分 article 批次）
4. **Sprint 3（Lane D）：**
   - Analyzer prompt + schema 補欄位（含 multi-domain guidance + legal_concepts + triggered_actors）
   - Auditor 改用 obligations input
   - Debug view 加 selection_reason 顯示
5. **驗收：** 跑 [tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md) 中英文版各一次

**Rollback：** `required_articles.json` 保留至 Sprint 3 結束驗收後刪除；任一 sprint 失敗可單獨退回。

---

## Test Strategy

| 層 | 測試類型 | 涵蓋 |
|---|---|---|
| Unit | `test_metadata_store` | json schema 驗證、cache 行為、缺漏處理 |
| Unit | `test_graph_retriever` | 各 query helper 對 fixture graph 的正確性 |
| Unit | `test_ingestion_annex` | Annex III 8 子點切分正確、id 對齊 |
| Unit | `test_analyzer_english` | 中文輸入產出英文 name；保留 original_name |
| Unit | `test_auditor_obligations` | obligation entry 引用正確；缺 obligation 走 fallback |
| Integration | `test_retrieval_pipeline` | 三段式 e2e（rule → graph → rerank） |
| Integration | `test_retriever_fallback` | rule+graph 空集合自動 fallback |
| E2E（manual） | `tests/fixtures/e2e-test-spec.md` 中英文版各一次 | 11.4 acceptance |

---

## Open Questions

1. `legal_actors.json` 是否必要？或可直接 inline 在 ontology 中 — **待 Lane B 起草時決定**

> **OQ2 — 已決定**：Annex 子點 node 使用 `(:Annex)` 加 `parent_id` 屬性，不新增 `(:AnnexSubpoint)` label。理由：schema 簡單；`query_related_nodes` 的 Cypher 不需改動；`ensure_schema` 只需加 `parent_id` index。

> **OQ3 — 已決定**：Auditor 對 `obligations.json` 缺漏的 article 軟降級：改用 KB chunk text 的首段 + `structlog.warning`，不 hard-fail。理由：obligations.json 初版覆蓋率 60%，過硬的 fail 條件會讓 30% 的 article 無法被 audit。

> **OQ4 — 已決定**：第一版 obligations.json 覆蓋率目標 60%（≥ 30 核心 article × provider + deployer）即可 ship；後續迭代補足。
