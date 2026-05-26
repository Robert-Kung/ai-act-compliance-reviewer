# Proposal: RAG Data Fidelity & Graph Leverage

**Change:** `rag-data-and-graph-alignment`
**Created:** 2026-05-25
**Status:** Review Complete (2026-05-25)
**Builds on:** `rag-optimization` (2026-05-22), `agent-flow-overhaul` (2026-05-21)

---

## Why

`frontend-phase1` 11.4 真實 e2e 試跑時，pipeline 在 Retriever 階段 hard-fail。深入追查後，發現問題不是單一 bug，而是**資料保真 + retrieval 策略 + 既有 graph 未充分利用**三方面的疊加：

1. **資料層**：[required_articles.json](backend/app/config/required_articles.json) 列了 `annex-iii-1` ~ `annex-iii-8` 但 KB 沒這些 id（KB 只有 chapter 級 `annex-I`..`annex-XIII`，且 case 不同）。source XHTML 的 Annex 子點是純文字編號，ingestion 未做 text-level 子點解析。
2. **Graph 層**：[graph_store.py](backend/app/rag/graph_store.py) 已建 7 種 node / 6 種 edge 完整 schema，`query_articles_by_concept` / `query_articles_by_actor` 等 helper 早寫好，但 retriever 從來沒呼叫過。實際只用了 `query_related_nodes` 做 2-hop 擴充，且擴充結果包含無 text 的 Concept node、製造雜訊。
3. **Retrieval 策略**：目前是「vector-first」靠 embedding 猜法源。對 EU AI Act 這種**高度結構化的法規領域**，這是錯的設計 — 法規 deterministic，risk_domain → required articles 應該是 rule-based 拿到、vector 只該負責 rerank。
4. **編碼問題**：Neo4j 寫入 title 時 em-dash 變 surrogate-escape（Qdrant 同欄位乾淨），來自 graph_store driver 端編碼設定缺漏。
5. **Cross-language**：Analyzer prompt 沒規定輸出語言，中文輸入 → 中文 feature name → retriever Query 1 用中文打英文 KB，召回率損失。

---

## What Changes

### Step 0 — Minimum Viable Fix（先解 hard-fail，不需其他 Lane）

`required_articles.json` 中 `annex-iii-{1..8}` 完全不存在於任何資料庫（Qdrant 只有 `annex-III`，Neo4j 同）。這是所有高風險 feature 的直接死因，一行 JSON 修改即可解除：

```
"annex-iii-1" → "annex-III"   （biometrics / critical_infrastructure / ...全部 domain 同理）
```

此修復讓 e2e pipeline 可跑通，為後續 Lane A~D 建立可驗收的基線。**在 Lane A 起始前必須先合入。**

### Data Layer — 結構化 metadata + Annex 子點保真

- 新增 `backend/app/config/risk_domain_to_articles.json`（取代 `required_articles.json` 的 `node_ids` 欄位）：以 graph relationship 為來源，不再列硬編碼 id
- 新增 `backend/app/config/obligations.json`：每個 article × 每個 actor（provider / deployer / user / authority）的義務 matrix，LLM 起草 + 人工 verify
- 新版 `backend/app/config/legal_ontology.json` v2：tech term → legal vocabulary 不再是 ad-hoc map，改 structured `{tech_term, legal_terms[], applicable_articles[], confidence}`
- Ingestion 補 Annex 子點 parsing：以 regex 切「1. Biometrics」「2. Critical infrastructure」...，新 id 規則 `annex-{ROMAN_LOWER}-{N}`（與 metadata 對齊）
- Neo4j 編碼**防禦性驗證**（非緊急 bug fix）：目前 DB 無 surrogate-escape（驗證結果為 0），但 `upsert_*` 加校驗防止未來 re-ingest 時出現 silent corrupt

### Graph Layer — 用滿既有 schema

**架構認知修正**：Concept / Actor 節點是 **graph traversal hub，不是 text source**。它們的 `id=NULL`、`text=NULL` 是正確的設計——它們的用途是導航，不是被 retrieve。正確利用方式：

- 給定 feature 的 `triggered_actors`（如 `"Provider"`） → `query_articles_by_actor("Provider")` → 65 條 obligation articles
- 給定 feature 的 `legal_concepts`（如 `"High-Risk AI System"`） → `query_articles_by_concept("High-Risk AI System")` → 54 條相關 articles
- 上述 helper 回傳 `set[article_id]`，由 Qdrant 負責拿 paragraph-level text（不從 Neo4j 取 text）

**現有資源（目前完全未用）**：

| Relationship | 數量 | 用途 |
|---|---|---|
| `IMPOSES_OBLIGATION_ON` | 208 | Article → Actor obligation mapping |
| `REGULATES` | 180 | Article → Concept 關聯 |
| `REFERENCES` | 371 | 條文交叉引用（1-hop 擴充） |

`query_related_nodes` 保留，但過濾 `text IS NULL` 的節點（即 Concept / Actor hop）。

### Retrieval Layer — 三段式 metadata-first 重構（零新增 LLM 呼叫）

從目前的「vector → graph expand」改為：
1. **Rule layer**：feature.risk_domain → `risk_domain_to_articles.json` 拿 baseline article id set（deterministic、可解釋）
2. **Graph layer**：`query_articles_by_actor` + `query_articles_by_concept` 補充候選集；1-hop REFERENCES 擴充；回傳 `set[article_id]`
3. **Vector rerank**：以 candidate article_ids 為 filter，在 Qdrant 的 paragraph-level chunks（bounded set < 50）做 hybrid RRF rerank

**Qdrant 的角色轉變**：不再是「盲搜全 756 chunks」，而是「paragraph-level text store + bounded semantic reranker」。Neo4j 截斷 Article.text 於 4000 chars；Qdrant 的段落 chunks 加總才是完整條文（art-9 有 11 個 paragraph chunk，合計 4086 chars）。

**Retriever 不增加 LLM 呼叫**：所有 retrieval 決策都是 rule-based 或 graph-based，LLM 只在 Analyzer（理解文件）和 Auditor（gap analysis）出現。

### Pipeline Layer — Agent 行為對齊

- Analyzer prompt 明訂 `name` / `description` 用 **英文**輸出（保留 `original_name` 欄位給前端顯示）
- Analyzer 補 schema 欄位 `legal_concepts[]`（固定 enum，LLM 從 description 選出相關概念）和 `triggered_actors[]`（`provider / deployer / user / authority`）
- **同一元件允許出現在多個 risk_domain 下**（例如「人臉識別系統」同時出現在 `biometrics` + `law_enforcement`）：這是正確行為，dedup key `(name, domain)` 保留，不合併跨 domain 的 feature
- Auditor 改用 `obligations.json` 做 precise gap check（不再只看 retrieved chunks 推論）
- Debug view (`/jobs/:id`) 顯示每個 chunk 的「為何被選」（rule / graph / vector）

### Module Layer — 新模組 + refactor

- 新增 `backend/app/rag/metadata_store.py`：讀 metadata files、cache、提供 query API
- 新增 `backend/app/rag/graph_retriever.py`：純 graph query，helpers 回傳 `set[article_id]`（不含 text，text 由 Qdrant 提供）
- 重構 [hybrid_retriever.py](backend/app/rag/hybrid_retriever.py) 為 orchestrator（依序呼叫 metadata_store → graph_retriever → vector rerank）
- 重構 `_ontology_mapper` 為 metadata-driven（不再 hard-code）

---

## 明確不做（this phase）

| 項目 | 原因 |
|---|---|
| Microsoft GraphRAG library 引入 | EU AI Act 已高度結構化，community detection overkill；用滿現有 Neo4j schema 即可 |
| 改用 LangChain / LangGraph RAG modules | 維持既有 hybrid_retriever 架構，僅內部重構 |
| KB 切換到 Postgres pgvector | Qdrant 仍是合適選擇 |
| Auditor 完全改用 deterministic rule（不用 LLM） | LLM 仍有助於語境判斷；改 LLM input 從 free-text → structured obligations |
| 多語言 KB（中文版 EU AI Act） | 歐盟官方 EN 為主；analyzer 強制英文 output 已足夠 |
| Concept / Actor 節點加 text | 它們是 graph traversal hub，不是 retrieval 節點；加 text 違背職責分工 |
| Retriever 增加 LLM 呼叫 | Retrieval 決策應是 rule-based / graph-based；LLM 只在 Analyzer 和 Auditor |

---

## Acceptance Criteria

### Step 0（pre-Lane）
- [ ] `required_articles.json` 中所有 `annex-iii-{N}` 改為 `annex-III`，commit 並重跑 e2e 確認不 hard-fail

### 資料保真
- [ ] KB ingest 後 Annex III 至少切出 8 個子點（biometrics / critical_infrastructure / education / employment / essential_services / law_enforcement / migration_border / justice_democracy）
- [ ] `risk_domain_to_articles.json` 涵蓋全部 8 個 high-risk domain × 至少 3 個 article 對照
- [ ] `obligations.json` 涵蓋 ≥ 30 條核心 article 的 provider + deployer 義務（≥ 60 entries）
- [ ] （防禦性）`upsert_*` 系列加校驗：發現 surrogate-escape codepoint raise + log，不 silent corrupt

### Retrieval 品質
- [ ] 對 [tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md)（中文金融 AI 規格）跑通完整 pipeline 不 hard-fail
- [ ] 純英文版同檔（手動翻譯）召回率 ≥ 中文版 95%
- [ ] 每個 retrieved chunk metadata 含 `selection_reason ∈ {rule, graph_concept, graph_actor, graph_reference, vector_rerank}`
- [ ] Concept / Actor nodes 不再出現在 retrieval 結果中（允許作為 graph traversal 中繼，不進 LegalChunk）
- [ ] 同一系統元件跨兩個 risk_domain 正確產出兩組獨立 retrieval 結果（multi-domain feature extraction）

### Pipeline
- [ ] Analyzer 對中文輸入產出的 `name` / `description` 為英文，`original_name` 保留原語
- [ ] Analyzer 對跨兩個 domain 的系統元件產出多條 SystemFeature（同 name，不同 risk_domain）
- [ ] Analyzer 產出的 `legal_concepts[]` 和 `triggered_actors[]` 非空，且值在 enum 範圍內
- [ ] Auditor 報告每個 gap 引用 ≥ 1 條具體 obligation entry（不只 article 連結）
- [ ] `/jobs/:id` debug view 顯示每個 chunk 的 selection_reason

### Test
- [ ] backend pytest ≥ 200 passing（含新增 metadata_store / graph_retriever / 重構 retriever 測試）
- [ ] 整合測試：中文 + 英文 fixture 各跑一次，斷言關鍵 article id 出現
- [ ] 對照測試：`required_articles.json` 退役後舊行為（hard-fail 邏輯）仍能保持

---

## 風險與緩解

| 風險 | 緩解 |
|---|---|
| Metadata 一次性人工成本高（estimate 40-60h） | LLM 起草 + 人工 verify；專家審查可分批；先求 60% 覆蓋率 ship、後續迭代 |
| Re-ingest KB 後現有測試 fixture 失效 | 同步更新 retriever-agent spec 的 scenario id 範例；舊 id 改 archive 註記 |
| Retriever metadata-first 後對未列入 metadata 的 edge case 漏召 | 保留 vector fallback：若 rule + graph 集合 < 5 chunks，fall back 到全 KB vector |
| Concept node 過濾過於激進、漏掉真有用的關聯 | Concept 只作為 graph traversal hub（拿 article_ids），不進 LegalChunk 列表；過濾條件是「不回傳 Concept/Actor 節點為 chunk」，而非剔除它們的 edges |
| LLM-generated obligations.json 有幻覺 | 強制人工 review 每筆；CI 加 schema 驗證 obligations 對 article 的覆蓋率 |
| Analyzer 對同一元件多 domain 輸出導致重複義務 gap | Auditor per-feature 獨立跑，Topology Auditor 負責跨 domain 的 emergent risk；不需額外去重邏輯 |
| legal_concepts / triggered_actors 由 LLM 選填可能漏選或填錯 | enum 在 prompt 中明確列出；validate + remap unknown value（同 risk_domain 的處理方式） |

---

## Phase 3 預留（不在本次範圍）

- KB global exploration UI（Qdrant collection stats、Neo4j 圖譜瀏覽）
- 多語言 KB（如中文版 EU AI Act parallel corpus）
- Obligations 自動更新機制（法規版本變更時）
- Cross-jurisdiction knowledge bases（GDPR、NIS2、DSA 等其他歐盟法規）

---

## 依賴關係 與 並行策略

```
Step 0: 最小可行修復      ← required_articles.json annex ID 修正（先合入，解除 hard-fail）
Lane A: 資料保真          ← Annex 子點 parsing + id 規則 + Neo4j encoding 防禦性校驗
Lane B: Metadata 預處理   ← LLM 起草 + 人工 verify (3 個 JSON files)
Lane C: Retriever 重構    ← 新增 metadata_store + graph_retriever，refactor hybrid_retriever
Lane D: Agent 對齊        ← Analyzer prompt + Auditor 改用 obligations matrix + debug view
```

**Execution order：**
1. **Step 0 先行**：一行 JSON 修改，合入 main，讓 e2e baseline 可跑
2. Lane A + Lane B 同步開（B 的 metadata 不依賴 A 修完）
3. Lane B 第一份 metadata（`risk_domain_to_articles.json`）出來後啟動 Lane C
4. Lane C retriever 介面 freeze 後啟動 Lane D
5. 全部完成後跑完整 e2e 驗證 + 11.4 真實文件
