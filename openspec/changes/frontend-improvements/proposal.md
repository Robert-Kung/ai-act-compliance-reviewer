# Proposal: Frontend Improvements

**Change:** `frontend-improvements`
**Created:** 2026-05-21
**Status:** Draft

---

## 目標

交付三個獨立的前端功能：
1. **PDF 匯出**：使用者可將合規報告匯出為 PDF（無後端依賴）
2. **Admin UI — Agent 管理**：檢視與熱更新各 Agent 的 system prompt（消費 `multi-agent-quality` 後端 API）
3. **Admin UI — Knowledge Base**：檢視 Qdrant/Neo4j 狀態、執行測試搜尋、觸發 ingest（消費 `rag-optimization` 後端 API）

---

## 背景與動機

PDF 匯出（Task 6.5）是回報結果給法務/合規人員的必要功能，目前只能截圖或手動複製。Admin UI 頁面原散落於 `multi-agent-quality` 與 `rag-optimization` 兩個 proposal，合併至此統一管理前端實作範圍。

---

## 依賴關係

```
frontend-improvements
├── PDF Export (P0)           ← 無外部依賴，可獨立先做
├── Admin: Agent Prompts (P1) ← 依賴 multi-agent-quality 後端 API
└── Admin: Knowledge Base (P1)← 依賴 rag-optimization 後端 API
```

---

## 範圍

### 做什麼

**P0 — PDF 匯出（Task 6.5，無後端依賴）**
- 在報告頁面加入「匯出 PDF」按鈕
- 實作方式：CSS `@media print` 樣式（優先）或 `jsPDF`（備選）
- 匯出內容：
  - 頁首：系統名稱、分析日期（ISO 8601）、job ID
  - 水印：「For informational purposes only — not legal advice」
  - 完整 gap 列表（severity、title、description、suggestion、legal references）
  - Executive summary（若存在）
  - 頁尾：disclaimer 文字
- Acceptance：A4 直式，中文字型正確渲染，不含互動元素（按鈕、展開箭頭）

**P1 — Admin UI：Agent Prompt 管理**

> 依賴：`multi-agent-quality` 的 `GET/PUT /api/v1/admin/agents/{name}/prompt` endpoints

Route：`/admin/agents`

功能：
- 列出 4 個 Agent（System Analyzer、Legal Retriever、Compliance Auditor、Report Synthesizer）
- 每個 Agent 顯示：當前 active prompt 內容、版本號、最後更新時間
- 可展開編輯 prompt，儲存後即時生效（不重啟服務）
- 版本歷史列表：可查看過去版本內容、一鍵回滾
- 顯示 Agent 流程圖（Analyzer → Retriever → Auditor → Synthesizer，含 conditional edges 說明）

**P1 — Admin UI：Knowledge Base 管理**

> 依賴：`rag-optimization` 的 `/api/v1/admin/knowledge-base/*` endpoints

Route：`/admin/knowledge-base`

功能：
- **Stats 面板**：
  - Qdrant：collection 名稱、vectors 數量、向量維度、dense/sparse 設定是否正確
  - Neo4j：節點數量（按 label 分組）、關係數量（按 type 分組）
- **測試搜尋**：
  - 輸入 query → 顯示 top-5 結果（article ID、relevance score、text excerpt）
  - 可選擇 dense-only 或 hybrid 模式，顯示差異
- **Ingest 控制**：
  - 「重新 ingest」按鈕（顯示確認對話框：「此操作將暫時中斷 pipeline，確認？」）
  - 進度顯示：parsing → embedding → upserting → graph building（WebSocket 串流）
  - 最後一次 ingest 的時間戳記與統計（chunks 數量、耗時）

**P2 — Admin UI：Job 歷史**

Route：`/admin/jobs`

> 後端需新增 `GET /api/v1/admin/jobs` 列表 endpoint（`multi-agent-quality` 範疇）

功能：
- 列出所有歷史 job（job ID、filename、狀態、建立時間、gap 數量）
- 展開可看每個 Agent 的 message log 與耗時
- 顯示 retry 次數與觸發原因（`context_retry_count`）

### 不做什麼

- 不做 prompt 的 A/B testing 框架
- 不做 Neo4j 2-hop 結果的互動式圖形視覺化（D3.js 等，scope 過大）
- 不做使用者權限系統（Admin UI 暫無 auth gate）
- 不做 ingest 的 blue-green 切換 UI（由後端處理，前端只顯示狀態）

---

## Acceptance Criteria

**PDF 匯出**
- [ ] 點擊「匯出 PDF」後瀏覽器觸發列印對話框或直接下載 PDF
- [ ] 匯出 PDF 包含 ISO 8601 日期、水印文字、完整 gap 列表
- [ ] 中文字型正確顯示，無亂碼

**Admin Agent Prompts**
- [ ] `/admin/agents` 正確顯示 4 個 Agent 及其 active prompt
- [ ] 修改並儲存 prompt 後，下一次 LLM 呼叫使用新 prompt（不重啟服務）
- [ ] 版本歷史列表可查詢與回滾

**Admin Knowledge Base**
- [ ] `/admin/knowledge-base` 正確顯示 Qdrant collection stats 與 Neo4j 節點/關係數量
- [ ] 測試搜尋可回傳結果（hybrid 模式下 BM25 結果可見）
- [ ] 點擊「重新 ingest」後顯示確認對話框，確認後顯示進度

**Admin Jobs**
- [ ] `/admin/jobs` 列出所有 job 記錄
- [ ] 展開後可看到各 Agent 的 message log 與 retry 資訊

---

## 技術邊界

- 前端框架：React + 現有 design system（Tailwind + shadcn/ui）
- PDF：`@media print` CSS（無額外 npm 套件；fallback `jsPDF` 若樣式不符）
- Admin routes：新增 React Router routes `/admin/*`
- WebSocket：使用現有 `/ws/jobs/{job_id}` 協定，Admin ingest progress 複用
- 不新增後端服務；Admin UI 後端 endpoints 分屬 `multi-agent-quality` 與 `rag-optimization` 範疇

---

## 已知風險

| 風險 | 緩解方式 |
|---|---|
| `@media print` 的 CSS 在不同瀏覽器渲染不一致 | 先在 Chrome/Firefox/Safari 測試；備選方案為 `jsPDF` |
| Admin UI 無 auth gate，任何人可修改 prompt | 短期接受（內部工具）；P2 可加 `X-Admin-Token` header 或 session auth |
| Ingest 進度 WebSocket 若連線中斷，前端無法得知最終結果 | 同時輪詢 `GET /admin/knowledge-base/stats`，每 5s 更新作為 fallback |
