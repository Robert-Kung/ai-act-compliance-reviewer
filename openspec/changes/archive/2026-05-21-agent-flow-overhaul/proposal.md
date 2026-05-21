# Proposal: Agent Flow Complete Overhaul

**Change:** `agent-flow-overhaul`
**Created:** 2026-05-20
**Status:** Draft — **最高優先級**

---

## 目標

對整個 Agent flow 做完整的架構討論與優化設計，建立清楚的端對端規格：
**「一份文件進來」→「一份合規報告出去」**的每個環節都要有明確的設計決策、錯誤處理、可觀察性。

這個 proposal 本質上是一份**設計討論文件**，目標是在動手實作前，把以下問題全部答清楚。

---

## 需要討論的核心問題

### 第一塊：檔案進來（Document Intake）

**問題 1 — 檔案類型與分塊策略**
- 目前 `_extract_text()` 對 PDF/Docx/TXT/MD 的處理方式：PDF 用 pypdf 逐頁 extract，Docx 用 paragraphs，TXT 直接 decode
- 問題：技術架構文件通常包含表格、圖表描述、程式碼片段，pypdf 的純文字 extract 會丟失大量結構資訊
- **討論：是否需要做文件分塊（chunking）？現在是把整份文件（截斷到前 15,000 字）丟給 Analyzer，合理嗎？**
- **討論：對於長文件（>15,000 字），截斷策略應該是什麼？截斷前面 vs 截斷後面 vs 摘要？**

**問題 2 — 文件品質檢查**
- 目前沒有任何「文件是否有效」的檢查
- 如果上傳的是一份空白 PDF、掃描圖片 PDF（無文字層）、或完全與 AI 無關的文件（例如財務報表），pipeline 會繼續跑，Analyzer 會輸出空的或無關的 features，Auditor 拿到空 features 後可能胡亂生成 gaps
- **討論：需要 pre-flight 文件品質檢查嗎？應該在哪個環節做？**

---

### 第二塊：Analyzer Agent

**問題 3 — Category 定義完整性**
- 目前 category 有：`llm`, `biometric`, `decision_system`, `data_processing`, `asr`, `recommendation`, `generation`, `classification`, `other`
- EU AI Act Annex III 定義的高風險 AI 領域包含：biometric identification, education, employment, essential services, law enforcement, migration, justice, democratic processes
- **討論：現有 category 是否能對應到 EU AI Act 的風險分類？還是需要新的 category scheme？**

**問題 4 — Feature 粒度**
- 一份微服務架構文件可能包含 10+ 個 AI 相關元件（各個 model、pipeline、決策系統）
- 現在所有 features 都平等地送入 Auditor，沒有優先排序或風險預估
- **討論：Analyzer 是否應該先做初步風險等級排序？高風險 features 優先進 Auditor？**

---

### 第三塊：Retriever Agent

**問題 5 — Query 生成策略**
- 目前 `_generate_queries()` 對每個 feature 生成 1 個 base query + N 個 risk indicator queries，上限 10 個
- 問題：query 的形式是 `"{category} {name} AI system requirements"`，非常泛泛，BM25 關鍵字搜尋對這種短語效果很差
- **討論：query 的生成策略是否應該更靠近 EU AI Act 的語言？例如「透明度義務」、「人類監督」、「Article 13」等具體法條關鍵字？**

**問題 6 — Retrieval 結果的覆蓋率**
- 目前 `top_k=5`，加上 2-hop graph expansion 最多幾十個 chunks
- EU AI Act 有 113 個 Articles + 180 個 Recitals + 13 個 Annexes，任何一個系統都可能觸及多個條款
- **討論：retrieval 的「足夠」標準是什麼？如何確保所有相關條款都被找到，而不只是最相似的 5 筆？**

**問題 7 — 空結果的處理**
- 目前 Qdrant 連線失敗時靜默回傳 `[]`（Task 5.2 已確認過這個行為）
- 當 retrieval 回傳空結果時，Auditor 拿到 0 個 legal chunks，可能產生沒有法條引用的 hallucinated gaps
- **討論：空結果應該是 hard failure（停止 pipeline）還是 soft failure（繼續但標記「無法引用法條」）？**

---

### 第四塊：Auditor Agent

**問題 8 — Gap 的品質標準**
- 目前 Auditor 輸出的 gap 包含 `severity`、`confidence`、`references`，但沒有驗證這些值的合理性
- `confidence: 0.1` 的 gap 和 `confidence: 0.9` 的 gap 在報告中是同等對待的
- **討論：confidence threshold 應該是多少？低 confidence 的 gap 要顯示還是隱藏還是降級？**

**問題 9 — 法條引用的正確性**
- Auditor 的 `references` 是 LLM 自己回傳的，不是從 Retriever 結果中查找的
- LLM 可能 hallucinate 不存在的 `node_id`（例如 `art-999`）
- **討論：是否需要驗證 `node_id` 確實存在於 Qdrant/Neo4j？還是只做 format 驗證？**

**問題 10 — 多輪 Audit**
- 目前架構是單輪 Audit（最多一次 re-retrieval）
- 複雜的 AI 系統（多個高風險元件）是否需要對每個 feature 分別做 audit？
- **討論：feature-level audit vs system-level audit 的取捨？**

---

### 第五塊：Synthesizer Agent

**問題 11 — Report 結構**
- 目前 Synthesizer 只是做數字統計（high/medium/low count）+ 轉發 gaps，沒有任何 LLM 介入
- 輸出的 Report 缺乏：整體合規性評估、建議優先處理順序、針對不同受眾（法務/技術/管理層）的摘要
- **討論：Synthesizer 要做多複雜？純 aggregation 還是加入 LLM 生成 executive summary？**

**問題 12 — Report 格式**
- 目前 `GapReport` 是 JSON，前端 `SplitView` 把它拆成兩欄顯示
- 使用者可能需要 PDF 報告、Word 文件、或可嵌入其他系統的 API 格式
- **討論：report 的輸出格式需求是什麼？**

---

### 第六塊：可觀察性與錯誤處理

**問題 13 — Pipeline 可觀察性**
- 目前每個 Agent 只發 WORKING / DONE 兩個 WebSocket message
- 無法知道：每個 Agent 花了多少時間、用了多少 tokens、LLM 呼叫幾次、哪個步驟是瓶頸
- **討論：要記錄哪些 metrics？用什麼方式（structlog / OpenTelemetry / 自訂）？**

**問題 14 — 錯誤恢復策略**
- 目前 LLM 呼叫失敗（timeout、rate limit、connection error）會直接拋出例外，job 標記 FAILED
- **討論：哪些錯誤應該 retry（rate limit、transient network）？哪些應該 fail fast（malformed response、quota exceeded）？retry exponential backoff 設定？**

---

## 預期產出（本 proposal apply 後）

這個 proposal 的 apply 結果不是程式碼，而是一份完整的**流程規格文件**，包含：

1. **端對端流程圖**：從 file upload 到 report download 的每個步驟、決策點、錯誤路徑
2. **每個 Agent 的規格卡**：輸入格式、輸出格式、錯誤處理、retry 策略、prompt 設計原則
3. **資料流規格**：每個步驟的輸入/輸出 schema，包含 optional fields 與 validation rules
4. **分塊策略決策**：文件 chunking 的最終方案（含 chunk size、overlap、hierarchy）
5. **Task checklist**：基於規格拆出的實作任務，每個 task 獨立可派工給 sub-agent

---

## 討論方式

建議按照以下順序逐一討論上述 14 個問題，每個問題給出：
- **決策**（選哪個方案）
- **理由**（為什麼）
- **邊界條件**（什麼情況下這個決策可能需要改）

可以用 `/office-hours` 或直接在 chat 中討論。所有決策記錄在本 proposal 的 `design.md`。

---

## Acceptance Criteria（規格完成標準）

- [ ] 14 個問題全部有明確決策記錄
- [ ] 端對端流程圖完成（Mermaid 格式）
- [ ] 每個 Agent 有規格卡
- [ ] 資料流 schema 完整定義
- [ ] 分塊策略確定
- [ ] 實作 task checklist 可直接用於派工

---

## 優先級說明

這個 proposal 是 Proposal 1（Multi-Agent 品質）和 Proposal 2（RAG 優化）的**前置工作**。

很多 Proposal 1 和 2 的實作決策（例如：query 生成策略、context cap 數字、retry 次數、category scheme）都應該在這裡討論清楚後再動手，否則會做一半又改。

**建議順序：先完成 agent-flow-overhaul 的規格，再用規格文件派工 multi-agent-quality 和 rag-optimization。**
