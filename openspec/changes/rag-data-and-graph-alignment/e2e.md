# End-to-End Data Flow: AI Act Compliance Review Pipeline

**目的**：追蹤一份文件從上傳到最終報告的完整資料流，標記每個模組、每次 LLM 介入、Qdrant / Neo4j 的存取單位，以及現有架構的瓶頸，為 Agentic RAG 進化提供基線。

---

## 0. 系統全景

```
┌─────────────────────────────────────────────────────────┐
│                    LangGraph StateGraph                  │
│                                                         │
│  analyze ──► retrieve ──► audit ──► synthesize ──► END  │
│                ▲                │                       │
│                └────────────────┘                       │
│              (needs_more_context retry, max 1 round)    │
└─────────────────────────────────────────────────────────┘

State key: ComplianceState (orchestrator.py:55)
  document_text / filename / job_id
  system_features   : list[SystemFeature]
  retrieval_results : dict[feature_name → list[LegalChunk]]
  compliance_gaps   : list[ComplianceGap]
  final_report      : GapReport | None
  messages          : list[AgentMessage]          ← WebSocket push
  context_retry_count : int                       ← Auditor retry gate
```

**外部服務端口**（Docker Compose）

| Service | Host port | Container port |
|---|---|---|
| FastAPI backend | 8079 | 8000 |
| Frontend (Express+Vite) | 3079 | 3000 |
| Qdrant | 6333 | 6333 |
| Neo4j Bolt | 7687 | 7687 |
| Neo4j Browser | 7474 | 7474 |
| Postgres | 5432 | 5432 |

---

## 1. 文件上傳入口

```
POST /api/v1/documents/upload
  routers/documents.py → _extract_text() → BackgroundTask(_run_job_background)
```

**文件格式支援**（documents.py:20-43）

| 副檔名 | 解析方式 |
|---|---|
| `.md` / `.txt` | UTF-8 decode |
| `.pdf` | `pypdf.PdfReader` → 逐頁 extract_text() 合併 |
| `.docx` | `python-docx` → 段落 text join |
| 其他 | UTF-8 decode（best-effort） |

解析後的 `document_text`（純文字）+ `job_id`（UUID）進入 Background Task，寫入 Postgres job record（`job_store`），狀態設為 `PROCESSING`，然後呼叫 `run_compliance_job()`。

---

## 2. Phase 1 — System Analyzer Agent

```
orchestrator.py:80  analyze_system()
  └─ chunker.StructureAwareChunker.split()          # 文件切塊
  └─ chunker.enrich_chunk()                         # 加 [Document:][Section:] header
  └─ asyncio.gather × N chunks                      # Map phase（semaphore=5）
       └─ analyzer.run_analyzer_on_chunk()          # LLM call × chunk
  └─ analyzer.reduce_features()                     # Reduce phase
```

### 2.1 文件切塊（chunker.py）

`StructureAwareChunker.split()` 根據副檔名選路徑：

```
Markdown → MarkdownHeaderTextSplitter (##/###/####)
           → DocumentChunk{ text, header_path, source_section, raw_text_hash }

PDF      → pypdf page extraction → paragraph split (double-newline)
           → skip paragraphs < 80 chars

Plain    → RecursiveCharacterTextSplitter(chunk_size=1500, overlap=200)
```

`enrich_chunk()` 在每個 chunk 前加：
```
[Document: filename.md] [Section: Section 3.2] [Path: ## Architecture > ### AI]
```

### 2.2 LLM 介入 #1 — Feature Extraction

**Module**: `analyzer.py:72 run_analyzer_on_chunk()`  
**Model**: `settings.vllm_default_model`（目前 `google/gemma-4-26b-a4b`）  
**Temperature**: 0.1  
**Input max**: 8000 chars / chunk

**System prompt** (`prompts/analyzer.md`)：要求依照 `<TAXONOMY_CONFIG>` 中注入的 `legal_taxonomy.json` 分類，輸出 JSON array。

**Taxonomy 注入來源** `config/legal_taxonomy.json`：
```json
risk_domains: {
  "biometrics": { "annex_iii_point": "1", ... },
  "critical_infrastructure": { ... },
  "education" / "employment" / "essential_services" /
  "law_enforcement" / "migration_border" / "justice_democracy" /
  "general_purpose"
}
capabilities: {
  "human_interaction" / "synthetic_generation" / "emotion_recognition"
}
```

**輸出** `list[SystemFeature]`（per chunk）：
```python
SystemFeature {
  name            : str        # 元件名
  description     : str        # 功能描述（含影響對象）
  risk_domain     : str        # 必須在 taxonomy 的 enum 內
  capabilities    : list[str]  # Article 50 觸發條件
  annex_iii_ref   : str        # e.g. "III.5"（general_purpose 為空）
  article_50_applies: bool
  risk_indicators : list[str]  # 觀察到的風險因子
  source_section  : str        # 由 chunker 填入
  header_path     : str        # 由 chunker 填入
  raw_text_hash   : str        # 由 chunker 填入
  _intended_purpose: str       # 非 TypedDict 欄位，reduce 後抽取
}
```

### 2.3 Reduce Phase（analyzer.py:143）

- Dedup key: `(name.lower(), risk_domain)`
- 碰撞時 merge `capabilities`（union）、`risk_indicators`（union）
- 優先排序：Annex III domains (0) → general_purpose+capabilities (1) → general_purpose (2)
- 抽取 `intended_purpose`（最後一個非空的 `_intended_purpose` 值）

---

## 3. Phase 2 — Legal Retriever Agent ← **核心瓶頸**

```
orchestrator.py:150  retrieve_legal()
  └─ retriever.run_retriever(system_features)
       └─ asyncio.gather × N features              # semaphore=5
            └─ retriever._retrieve_for_feature()
                 └─ retriever._generate_queries()  # 生成 3 種 query
                 └─ hybrid_retriever.hybrid_search() × 3  # 平行
                      └─ vector_store.embed_text()         # Embedding call
                      └─ vector_store.build_sparse_vector() # BM25
                      └─ Qdrant query_points (RRF fusion)
                      └─ graph_store.query_related_nodes()  # 2-hop expand
                 └─ coverage check + FALLBACK_QUERIES loop
```

### 3.1 Query 生成（retriever.py:224）

三條 query，無 LLM 介入（純字串拼接）：

| Query | 構成 |
|---|---|
| Q1 technical | `feature.name + feature.description[:200]` |
| Q2 legal vocab | ontology map → top 5 legal terms + "EU AI Act compliance obligations" |
| Q3 domain | `annex_iii_ref` 存在時："Annex III {ref} {domain} AI requirements" |

**LegalOntologyMapper**（retriever.py:55）從 `config/legal_ontology.json` 的 `tech_to_legal` map 做 keyword match。以 `employment` feature 為例：
```
feature.name = "人才篩選系統" → name_lower = "人才篩選系統"
tech_to_legal 的 key 是英文（"recruitment", "cv_screening"...）
→ 如果 feature name 是中文，ontology mapper 命中率趨近 0
→ Q2 fallback：直接用 "EU AI Act employment AI system compliance requirements"
```

**這是 Cross-language 問題的精確路徑。**

### 3.2 Embedding（vector_store.py:100）

**LLM 介入 #2 — Embedding**（非生成式，純向量計算）

```python
POST {EMBEDDING_SERVER_BASE_URL}/v1/embeddings
  body: { "input": query_string, "model": "text-embedding-nomic-embed-text-v2-moe" }
  output: float[768]
```

BM25 sparse vector：`build_sparse_vector()` 用 MD5 hash 做 deterministic token indexing（避免 PYTHONHASHSEED 問題），output `(indices[], values[])`。

### 3.3 Qdrant 存取（hybrid_retriever.py:102）

**集合**：`eu_ai_act_chunks`（756 points）

**查詢方式**：Hybrid RRF（dense cosine + BM25 sparse）

```python
query_points(
  collection_name="eu_ai_act_chunks",
  prefetch=[
    Prefetch(query=dense_embedding, using="dense", limit=top_k*2),  # 40
    Prefetch(query=SparseVector(...), using="bm25", limit=top_k*2), # 40
  ],
  query=FusionQuery(fusion=Fusion.RRF),
  limit=top_k,   # 20
  with_payload=True,
)
```

**RRF score 特性**：`1/(k+rank)`，k=60；756 chunks 下 max score ≈ 0.016。`min_score=0.005` 才是有效下限（不可用 `score_threshold=0.4`）。

**每個回傳 Point 的 payload**：

```json
{
  "chunk_id"    : "art-13-p1",        // ← Retriever 用作 node_id
  "article_id"  : "art-13",
  "chapter_id"  : "cpt_III",
  "paragraph_id": "art-13-p1",
  "title"       : "Paragraph 1",
  "level"       : "paragraph",        // paragraph | article | annex | definition
  "text"        : "...",
  "actors"      : ["Provider", "Deployer"],
  "concepts"    : ["Transparency Obligation"],
  "term"        : null
}
```

轉換為 `LegalChunk`：
```python
{ "node_id": h.payload["chunk_id"], "article": h.payload["title"],
  "text": h.payload["text"], "relevance_score": h.score, "related_nodes": [] }
```

### 3.4 Neo4j Graph Expand（hybrid_retriever.py:160）

從 vector 結果的每個 `node_id` 出發，做 2-hop 展開：

```cypher
MATCH (n {id: $node_id})
  -[:CONTAINS|REFERENCES|REFERENCED_BY|DEFINES|REGULATES|IMPOSES_OBLIGATION_ON*1..2]-
  (related)
RETURN DISTINCT
  coalesce(related.id, related.name) AS id,
  coalesce(related.title, related.name, related.id) AS title,
  related.text AS text
LIMIT 20
```

**問題**：`Concept` 節點 `id=NULL`、`text=NULL`；`Actor` 節點 `id=NULL`、無 text。這些節點會被收入 expansion 結果，加入 `expanded` list 時 text 為空，對 Auditor 完全無用。

**目前 graph 能力完全未使用**：

| graph_store.py 函式 | 狀態 |
|---|---|
| `query_related_nodes()` | ✅ 有在呼叫（但帶噪聲） |
| `query_articles_by_concept()` | ❌ 存在但從未呼叫 |
| `query_articles_by_actor()` | ❌ 存在但從未呼叫 |

Neo4j 實際有的關係（可利用但未用）：

| 關係 | 數量 | 語意 |
|---|---|---|
| `IMPOSES_OBLIGATION_ON` | 208 | Article → Actor：哪些條文要求哪個角色負責 |
| `REGULATES` | 180 | Article → Concept：哪些條文規範哪個法律概念 |
| `REFERENCES` | 371 | Article → Article/Annex：條文間交叉引用 |
| `CONTAINS` | 655 | Chapter/Article → 子節點 |

### 3.5 Coverage Check → Hard Fail（retriever.py:155）

```python
required_ids = set(_REQUIRED_ARTICLES.get(feature.risk_domain, []))
# e.g. "essential_services" → {"art-13", "art-14", "art-15", "annex-iii-5"}

retrieved_ids = {c["node_id"] for c in chunks}
# e.g. {"art-13-p1", "art-14", "annex-III", "art-9", ...}

missing = required_ids - retrieved_ids
# → {"annex-iii-5"}  ← 永遠不會消失，因為 Qdrant 裡根本沒這個 chunk_id
```

`required_articles.json` 內的 `annex-iii-1` ~ `annex-iii-8` 不存在於任何資料庫中：

| 設定中的 ID | Qdrant 的實際 ID | Neo4j 的實際 ID |
|---|---|---|
| `annex-iii-1` | ❌ 不存在 | ❌ 不存在 |
| `annex-iii-2` | ❌ 不存在 | ❌ 不存在 |
| （...同上，共 8 個） | | |
| — | `annex-III`（單一大 blob） | `annex-III`（單一節點） |

FALLBACK_QUERIES 的 3 次重試只是用語意查詢去找 `annex-iii-5`，找回來的是 `annex-III`（完整 Annex III blob），但 chunk_id 仍是 `"annex-III"`，不符 `"annex-iii-5"`，coverage check 永遠 fail。

```python
# 3 次 retry 後：
raise RetrievalHardFailError(
    f"Required articles {'annex-iii-5'} not found for high-risk feature ..."
)
# → orchestrator 捕獲後 re-raise → job 狀態 FAILED
```

---

## 4. Phase 3 — Compliance Auditor Agent

```
orchestrator.py:189  audit_compliance()
  └─ auditor.run_auditor(features, retrieval_results, intended_purpose)
       ├─ Pass 1: asyncio.gather × N features        # Micro-Audit，semaphore=5
       │    └─ auditor._run_micro_audit(feature, chunks)   # LLM call
       └─ Pass 2: sequential                          # Topology Audit
            └─ auditor._run_topology_audit(summary, intended_purpose)  # LLM call
```

### 4.1 LLM 介入 #3 — Micro Audit（per-feature）

**Module**: `auditor.py:135 _run_micro_audit()`  
**Temperature**: 0.2  

**Input 構成**：
```
[SystemFeature 描述]（name, domain, capabilities, annex_iii_ref, description）
[Retrieved_Context]：每個 chunk 取前 MAX_CHUNK_CHARS=400 chars，總上限 MAX_LEGAL_CHARS=6000
```

**System prompt** (`prompts/micro_audit.md`)：要求 closed-book，只引用 `<Retrieved_Context>` 中出現的條文；設 `needs_more_context=true` 當法律依據不足。

**輸出**：
```json
{ "gaps": [{ "id", "severity", "title", "description", "suggestion",
             "tags", "confidence", "references": [{node_id, text, article}],
             "needs_more_context": false }],
  "needs_more_context": false }
```

**Hallucination filter**（auditor.py:72 `validate_references()`）：驗證 gap 引用的每個 `node_id` 存在於當前 feature 的 retrieved chunks 中；發現偽造 node_id 即 `raise HallucinationError` → 丟棄該 gap。

**Confidence tiers**（auditor.py:98）：
- `≥ 0.80` → `"confirmed"`
- `≥ 0.40` → `"potential"`
- `< 0.40` → `"noise"` → 過濾掉不進報告

### 4.2 LLM 介入 #4 — Topology Audit

**Module**: `auditor.py:224 _run_topology_audit()`  
**Temperature**: 0.2  
**觸發條件**：`len(system_features) > 1`

Input 是 per-feature 的壓縮摘要（每個 feature 最多 3 gaps + domain/capabilities 資訊）+ `intended_purpose`，找跨元件的 emergent risk（例如：元件 A 單獨合規，但 A+B 組合使用才觸發的義務）。

輸出 `emergent_gaps`，`emergent_risk=True` 標記，在最終報告中獨立 section。

### 4.3 Context Retry Loop（orchestrator.py:265）

```python
def route_after_auditor(state):
    needs_more = any(g.needs_more_context for g in gaps)
    if needs_more and state.context_retry_count < 1:
        return "retrieve"  # 回 Retriever 重跑一次
    return "synthesize"
```

`context_retry_count` 上限 1，避免無限迴圈。但因為 Retriever 的 hard-fail 問題，這個 retry 路徑目前完全不可達（pipeline 在 retrieve 階段就掛了）。

---

## 5. Phase 4 — Report Synthesizer Agent

```
orchestrator.py:224  synthesize_report()
  └─ synthesizer.run_synthesizer(job_id, gaps, system_features)
       └─ LLM #5: _generate_executive_summary()
```

### LLM 介入 #5 — Executive Summary

**Temperature**: 0.3  
Input：壓縮的 gap list（confidence tier `confirmed` + `potential`，最多 MAX_GAPS_IN_REPORT=20）  
輸出：`≤300-word` 執行摘要字串

**GapReport 結構**（models/report.py）：
```python
GapReport {
  job_id           : str
  summary          : ReportSummary { high_risk, medium_risk, low_risk, total_gaps }
  gaps             : list[ComplianceGap]   # standard gaps（sorted）
  emergent_risks   : list[ComplianceGap]   # topology audit results
  domain_breakdown : dict[str, int]
  system_features  : list[dict]
  executive_summary: str
  disclaimer       : str
  generated_at     : str
}
```

Gap 排序：Annex III domains first → 按 confidence tier → 按 id 字母序。

---

## 6. Config 架構

```
backend/app/
├── config.py               Settings（pydantic-settings）
│                             vllm_base_url, embedding_server_base_url,
│                             qdrant_host/port, neo4j_uri/user/password,
│                             postgres_dsn, llm_provider
├── constants.py              MAX_CONCURRENT_LLM_CALLS=5
│                             MAX_CONCURRENT_RETRIEVAL_CALLS=5
│                             MAX_CHUNK_CHARS=400, MAX_LEGAL_CHARS=6000
│                             _ANNEX_III_DOMAINS (frozenset, 8 個)
└── config/
    ├── legal_taxonomy.json   Analyzer 用：risk_domain enum + capability enum
    ├── legal_ontology.json   Retriever 用：tech term → EU legal vocab map
    └── required_articles.json  Retriever 用：domain → required node_id[] + fallback queries
                                ⚠️  annex-iii-{1..8} 與 DB 中實際 ID 不符
```

---

## 7. 資料庫存取單位對照

### Qdrant — `eu_ai_act_chunks`（756 points）

| `level` | chunk_id 規則 | 舉例 | 數量（估計） |
|---|---|---|---|
| `"paragraph"` | `art-{N}-p{M}` or `art-{N}-pt-{vi}` | `art-13-p1` | ~542 |
| `"article"` | `art-{N}` | `art-82` | ~113 |
| `"annex"` | `annex-{ROMAN}` | `annex-III` | 13 |
| `"definition"` | `def-{N}` or 類似 | — | ~75 |

**向量格式**：dense 768-dim（Cosine）+ sparse BM25（MD5 hash 索引，整數 bucket）

**Retriever 用 `chunk_id` 做 node_id**；Coverage check 比對的也是 `chunk_id`，與 `required_articles.json` 設定的 ID **必須精確字串匹配**。

### Neo4j — 779 nodes / 1518 edges

**Node 主鍵規則**：

| Label | 主鍵 property | 內容 property | 備註 |
|---|---|---|---|
| `Article` | `id`（同 Qdrant article_id） | `title`, `text`（4000 char） | 含完整條文 |
| `Paragraph` | `id`（同 Qdrant chunk_id） | `article_id`, `text`（2000 char） | |
| `Annex` | `id`（如 `annex-III`） | `title`, `text`（4000 char） | 全文 blob，無子點拆分 |
| `Definition` | `id` | `term`, `meaning` | |
| `Chapter` | `id` | `title` | 無 text |
| `Concept` | `name`（唯一鍵，**id=NULL**） | **text=NULL** | 純結構節點，無法 retrieve |
| `Actor` | `name`（唯一鍵，**id=NULL**） | 無 text | 純結構節點 |

**`query_related_nodes()` 的問題**：對 `Concept` 節點，`id=NULL` → `coalesce(related.id, related.name)` 回傳 `name`；但 `text=NULL`，加入 retrieval 後 Auditor 拿到的是空字串。

---

## 8. LLM 介入全覽

| # | 位置 | 類型 | Model | Temp | Input 上限 | 輸出型別 |
|---|---|---|---|---|---|---|
| 1 | `analyzer.run_analyzer_on_chunk()` | Feature extraction | vllm_default | 0.1 | 8000 chars | `list[SystemFeature]` |
| 2 | `vector_store.embed_text()` | Embedding | nomic-embed-v2-moe | — | query string | `float[768]` |
| 3 | `auditor._run_micro_audit()` | Gap analysis | vllm_default | 0.2 | 6000 chars legal | `{gaps[], needs_more}` |
| 4 | `auditor._run_topology_audit()` | Emergent risk | vllm_default | 0.2 | compressed summary | `{emergent_gaps[]}` |
| 5 | `synthesizer._generate_executive_summary()` | Summary | vllm_default | 0.3 | 20 gaps × 200 chars | `{executive_summary}` |

LLM #2（Embedding）每次 query 各打一次（Q1/Q2/Q3 × N features = 3N embedding calls）。

---

## 9. 現有架構問題地圖

```
[Analyzer] ──────────────────────────────────── ⚠️ Cross-language
  中文 input → feature.name = "人才篩選系統"
  _generate_queries() 直接拼字串
  → Q1 中文 query 打英文 KB → 召回率 ↓
  → Q2 ontology mapper 對中文 key 命中率 ≈ 0

[Retriever Coverage Check] ──────────────────── 💥 Hard Fail Root Cause
  required_articles.json["essential_services"]["node_ids"]
    = ["art-13", "art-14", "art-15", "annex-iii-5"]
  Qdrant chunk_id 中沒有 "annex-iii-5"（只有 "annex-III"）
  → missing = {"annex-iii-5"} 永遠不會消失
  → 3 次 fallback → RetrievalHardFailError

[Graph Expand] ───────────────────────────────── ⚠️ 噪聲 + 未充分利用
  query_related_nodes 2-hop 拉到 Concept nodes
  → text = NULL → Auditor 拿到空 chunk
  query_articles_by_concept / query_articles_by_actor
  → 存在但從未呼叫（208 條 IMPOSES_OBLIGATION_ON 完全閒置）

[Retrieval Strategy] ────────────────────────── ⚠️ 設計錯誤
  vector-first 用語意搜尋去找 deterministic 法規條文
  → "哪些條文適用 employment AI"應是 rule-based 查表
  → vector 應只負責在已知候選集內 rerank
```

---

## 10. 目標：進化為 Agentic RAG

目前架構是 **Retrieval-Augmented Generation（RAG）**：一次性 retrieve → 送 LLM 生成。進化目標是 **Agentic RAG**：LangGraph 中的 Retriever 本身成為一個 Agent，能夠迭代規劃、選擇不同 retrieval 工具、自我評估。

### 現在 vs 目標

```
[現在] Fixed Pipeline RAG
  query → hybrid_search() → graph_expand() → coverage_check
  每個 feature 走固定流程，不能根據情況調整策略。

[目標] Agentic RAG
  Retriever Agent 有工具箱，能自主決定呼叫哪個工具：

  Tools:
    ① rule_lookup(risk_domain)           → 從 metadata JSON 拿 baseline articles（確定性）
    ② graph_actor_query(actor_name)      → Neo4j IMPOSES_OBLIGATION_ON（利用閒置的 208 edges）
    ③ graph_concept_query(concept)       → Neo4j REGULATES（利用閒置的 180 edges）
    ④ graph_reference_expand(article_id) → Neo4j 2-hop REFERENCES（已有，但需過濾 Concept）
    ⑤ vector_rerank(candidate_ids, query)→ Qdrant filter-then-search（在已知集合內 rerank）

  Strategy:
    Step 1: rule_lookup → baseline article set（deterministic，0 hallucination）
    Step 2: graph_actor_query + graph_concept_query → 補漏召回
    Step 3: graph_reference_expand → 2-hop 擴充（過濾無 text 節點）
    Step 4: vector_rerank(all_candidates) → top-K（search space < 50，不再打全 KB）

  Self-evaluation:
    - 每個 chunk 附 selection_reason ∈ {rule, graph_actor, graph_concept, graph_ref, vector}
    - Retriever Agent 可自我判斷：「coverage 夠了嗎？需要追加哪個工具？」
    - 上限 budget（e.g. 3 tool calls per feature）防無限迴圈
```

### 三段式 retrieval（proposal 定義的 Lane C 實作）

```
Tier 1: Rule Layer      ─ metadata_store.required_articles(risk_domain)
                           確定性，100% precision，回傳 baseline article id set

Tier 2: Graph Layer     ─ graph_retriever.expand_from_articles(ids, hops=1)
                           利用 Neo4j REFERENCES/IMPOSES_OBLIGATION_ON
                           + articles_for_concept(concept) / articles_for_actor(actor)
                           過濾：text IS NULL OR len(text) < 20 的節點剔除

Tier 3: Vector Rerank   ─ vector_reranker.rerank(query, candidate_ids, top_k=15)
                           只在 Tier1+Tier2 的 bounded set（< 50 chunks）中跑 RRF
                           不再對全 756 chunks 盲搜
```

每個 `LegalChunk` 增加 `selection_reason` 欄位，讓前端 debug view 可視化為什麼這個 chunk 被選。

### Agentic 設計原則

1. **Deterministic first**：法規 domain 中確定的事（哪些條文適用 employment AI）應該用 rule-based lookup，不應讓 LLM 猜。
2. **Graph 是 index，vector 是 reranker**：用 Neo4j 的 knowledge graph 縮小搜尋空間，再讓向量相似度排名。
3. **Selection reason 可解釋**：每個 chunk 知道自己是怎麼進來的，Auditor 可以給予不同的信任權重。
4. **Agent budget**：Retriever 每個 feature 最多 N 次工具呼叫，有 fallback 但有上限，不依賴 RetrievalHardFailError 作為唯一停止條件。
5. **Language invariance**：Analyzer 強制英文 `name`/`description` 輸出，retrieval 查的是英文 KB，cross-language 問題在 intake 端消除。

---

## Appendix：模組依賴圖

```
routers/documents.py
  └─ services/orchestrator.py         (LangGraph StateGraph)
       ├─ services/chunker.py
       ├─ services/analyzer.py        → config/legal_taxonomy.json
       │                               → prompts/analyzer.md
       │                               → services/llm_utils.py
       │                               → services/retry.py
       ├─ services/retriever.py       → config/legal_ontology.json
       │                               → config/required_articles.json
       │                               → rag/hybrid_retriever.py
       │                                    ├─ rag/vector_store.py  → Qdrant
       │                                    └─ rag/graph_store.py   → Neo4j
       ├─ services/auditor.py         → prompts/micro_audit.md
       │                               → prompts/topology_audit.md
       │                               → services/llm_utils.py
       └─ services/synthesizer.py     → prompts/synthesizer.md
                                       → models/report.py

services/job_store.py                 → db/session.py → Postgres
models/debug.py                       (JobDebugSnapshot per-step)
config.py                             (Settings via pydantic-settings + .env)
constants.py                          (concurrency limits, char limits)
```
