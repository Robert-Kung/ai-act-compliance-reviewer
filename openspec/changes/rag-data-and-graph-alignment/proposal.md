# Proposal: RAG Data Fidelity & Graph Leverage

**Change:** `rag-data-and-graph-alignment`
**Created:** 2026-05-25
**Status:** Draft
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

### Data Layer — 結構化 metadata + Annex 子點保真
- 新增 `backend/app/config/risk_domain_to_articles.json`（取代 `required_articles.json` 的 `node_ids` 欄位）：以 graph relationship 為來源，不再列硬編碼 id
- 新增 `backend/app/config/obligations.json`：每個 article × 每個 actor（provider / deployer / user / authority）的義務 matrix，LLM 起草 + 人工 verify
- 新版 `backend/app/config/legal_ontology.json` v2：tech term → legal vocabulary 不再是 ad-hoc map，改 structured `{tech_term, legal_terms[], applicable_articles[], confidence}`
- Ingestion 補 Annex 子點 parsing：以 regex 切「1. Biometrics」「2. Critical infrastructure」...，新 id 規則 `annex-{ROMAN_LOWER}-{N}`（與 metadata 對齊）
- Neo4j title / text 編碼修復（driver `encoding='utf-8'` + ingestion 端 `.encode('utf-8').decode('utf-8')` 校驗）

### Graph Layer — 用滿既有 schema
- Retriever 改用 `query_articles_by_concept` / `query_articles_by_actor` 做 candidate 篩選
- `query_related_nodes` 過濾 Concept node（無 text 或 text 過短）
- 新增 graph query：`query_articles_by_risk_domain` + `query_obligations_for(article, actor)`
- Neo4j 加 metadata-derived 屬性：`Article.applies_to_risk_domains: list[str]`、`Article.obligations: dict[actor → list[str]]`

### Retrieval Layer — 三段式 metadata-first 重構
從目前的「vector → graph expand」改為：
1. **Rule layer**：feature.risk_domain → `risk_domain_to_articles.json` 拿 baseline article id set（deterministic、可解釋）
2. **Graph layer**：baseline set 走 Neo4j 2-hop（REFERENCES / DEFINES）拿關聯條文；用 `query_articles_by_concept` 補 concept-relevant chunks
3. **Vector rerank**：在上述 bounded set（< 50 chunks）內用 hybrid vector 做 rerank（不再對全 KB 撈）

### Pipeline Layer — Agent 行為對齊
- Analyzer prompt 明訂 `name` / `description` 用 **英文**輸出（保留 `original_name` 欄位給前端顯示）；補 schema 欄位 `legal_concepts[]` / `obligations_to_check[]`，由 LLM 從 description 推導
- Auditor 改用 `obligations.json` 做 precise gap check（不再只看 retrieved chunks 推論）
- Debug view (`/jobs/:id`) 顯示每個 chunk 的「為何被選」（rule / graph / vector）

### Module Layer — 新模組 + refactor
- 新增 `backend/app/rag/metadata_store.py`：讀 metadata files、cache、提供 query API
- 新增 `backend/app/rag/graph_retriever.py`：純 graph query（不打 Qdrant）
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

---

## Acceptance Criteria

### 資料保真
- [ ] KB ingest 後 Annex III 至少切出 8 個子點（biometrics / critical_infrastructure / education / employment / essential_services / law_enforcement / migration_border / justice_democracy）
- [ ] Neo4j 所有 title / text 欄位無 surrogate-escape codepoint（`0xD800-0xDFFF`）
- [ ] `risk_domain_to_articles.json` 涵蓋全部 8 個 high-risk domain × 至少 3 個 article 對照
- [ ] `obligations.json` 涵蓋 ≥ 30 條核心 article 的 provider + deployer 義務（≥ 60 entries）

### Retrieval 品質
- [ ] 對 [tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md)（中文金融 AI 規格）跑通完整 pipeline 不 hard-fail
- [ ] 純英文版同檔（手動翻譯）召回率 ≥ 中文版 95%
- [ ] 每個 retrieved chunk metadata 含 `selection_reason ∈ {rule, graph_concept, graph_actor, graph_reference, vector_rerank}`
- [ ] Concept node 不再出現在 retrieval 結果中

### Pipeline
- [ ] Analyzer 對中文輸入產出的 `name` / `description` 為英文，`original_name` 保留原語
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
| Neo4j schema 加屬性後既有 ingest 不相容 | Schema migration script + ensure_schema 加屬性確認 |
| Concept node 過濾過於激進、漏掉真有用的關聯 | 過濾條件改成「text 為空且 hop>1」而非「凡 Concept 皆去」 |
| LLM-generated obligations.json 有幻覺 | 強制人工 review 每筆；CI 加 schema 驗證 obligations 對 article 的覆蓋率 |

---

## Phase 3 預留（不在本次範圍）

- KB global exploration UI（Qdrant collection stats、Neo4j 圖譜瀏覽）
- 多語言 KB（如中文版 EU AI Act parallel corpus）
- Obligations 自動更新機制（法規版本變更時）
- Cross-jurisdiction knowledge bases（GDPR、NIS2、DSA 等其他歐盟法規）

---

## 依賴關係 與 並行策略

```
Lane A: 資料保真          ← Annex 子點 parsing + id 規則 + Neo4j encoding
Lane B: Metadata 預處理   ← LLM 起草 + 人工 verify (3 個 JSON files)
Lane C: Retriever 重構    ← 新增 metadata_store + graph_retriever，refactor hybrid_retriever
Lane D: Agent 對齊        ← Analyzer prompt + Auditor 改用 obligations matrix + debug view
```

**Execution order：**
1. Lane A + Lane B 同步開（B 的 metadata 不依賴 A 修完）
2. Lane B 第一份 metadata（`risk_domain_to_articles.json`）出來後啟動 Lane C
3. Lane C retriever 介面 freeze 後啟動 Lane D
4. 全部完成後跑完整 e2e 驗證 + 11.4 真實文件
