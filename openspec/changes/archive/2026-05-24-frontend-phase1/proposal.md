# Proposal: Frontend Phase 1

**Change:** `frontend-phase1`
**Created:** 2026-05-22
**Status:** Draft
**Supersedes:** `frontend-improvements`（已 archive 前刪除，從未執行）

---

## Why

前端自 `backend-integration`（2026-05-20）以後未動架構，至今仍為 React 19 + Vite + Tailwind v4 + 三態 SPA。隨著 backend / RAG 多輪迭代，兩個真實需求浮現：

1. **對外使用者（法務 + 合規團隊）**：目前無法把分析結果存檔或分享，只能截圖。Side project 階段已有 demo 需求。
2. **對內使用者（單人 debug）**：目前 debug 方式是看 Docker logs，跨 4 個 agent 的 retry / timing / retrieval 結果都散落在巨量 log 內，無法快速定位「哪個 agent 慢、retriever 拿到什麼 chunks」。

前一份 `frontend-improvements` proposal（2026-05-21）已過時：P1 Admin Agent Prompts 假設 DB-backed hot-reload，但 `multi-agent-quality` 已決定改為 file-based + restart；P1 KB 與 P2 Jobs 的後端 admin endpoints 全部不存在。所以重寫一份貼合目前真實使用情境的版本。

---

## What Changes

### P0-A 對外：PDF Export
- 報告頁加入「匯出 PDF」按鈕，使用 CSS `@media print` 為主要實作
- 內容包含 executive summary、完整 gaps（severity / title / description / suggestion / references）、ISO 8601 日期、水印「For informational purposes only — not legal advice」
- 中文字型在 Docker container 內必須正確渲染（已知風險）

### P0-B 對內：Job Detail Debug View
- 新增 React Router，導入 `/jobs/:job_id` 路由
- 入口：URL 直接輸入（不在 results 頁加跳轉按鈕，保持對外介面乾淨）
- 內容：
  - LangGraph pipeline 靜態圖（4 個 agent 節點 + conditional edges），每個 agent 顯示 status / duration / retry count / error detail
  - 各 agent 完整 message log（含 timestamp、duration_ms）
  - **Retriever per-feature retrieved chunks**：只顯示送進 LLM 的 chunks（不顯示被丟棄的低分 chunks，避免資訊爆炸）
  - 各 agent input / output size 統計（chars / chunks 數量）
- **Live 觀察**（plan-eng-review D2 決議）：JobDebugRoute 訂閱現有 `/ws/v1/agents/status/{job_id}` WebSocket，pipeline 進行中可即時看到 agent 狀態變化；複用 `AgentTrail.tsx` 的 WebSocket 邏輯。三種狀態（job 未開始 / 進行中 / 已完成）皆需處理。

### Backend 必要配合（critical path）
- 擴充 `app/services/job_store.py` 的 `Job` dataclass：新增單一欄位 `state: Optional[ComplianceState]`（**D4 決議** — 直接 hold LangGraph TypedDict，避免與 `ComplianceState` 重複 6 個欄位）
- `orchestrator.py` 既有 `run_compliance_job(on_message=...)` callback pattern 擴充：新增 `on_state_update: Optional[Callable[[dict], Awaitable[None]]]` 參數；在 `astream` loop 內把 `state_update` 透過此 callback 廣播給 router。**Orchestrator 仍然不直接 import `job_store`**（**D3 決議** — 沿用既有架構邊界）
- Router 在 `documents.py` 註冊 `on_state_update` callback，呼叫 `job_store.set_state()` 寫入。Callback 必須 try/except 包覆 + structlog 記錄，**callback 失敗絕不阻塞 pipeline**（**Failure Mode T5** — 否則是 silent failure 來源）
- 新增 `GET /api/v1/jobs/{id}/debug` endpoint，回傳 `JobDebugSnapshot`（schema 在 design.md）
- 採單一 debug endpoint（不拆多個 — payload 預估 80–100KB 可接受；分多 API 反而徒增 RTT）

### 架構動的部分
- 首次引入 `react-router-dom`
- `App.tsx` 從 `useState` 三態切換改為 routed（`/` 為 upload+processing+results 主流程，`/jobs/:id` 為 debug 頁）
- **`Header.tsx` 內化 routing 邏輯**（**D5 決議**）：以 `useNavigate` + `useLocation` 自行判斷在 `/` 或 `/jobs/:id` 的對應行為，`onReset` prop 改為 optional callback
- 維持 Tailwind v4 + lucide-react + motion 三個現有依賴
- **明確不加** `shadcn/ui`（Tailwind v4 相容性未穩、scope 過大）
- LangGraph 靜態圖以 Tailwind + motion 自繪，不引入 d3 / reactflow / cytoscape

### Test 基建（D6 決議 — Full boil-the-lake）
- **Backend 補齊**：`Job` LRU eviction、orchestrator `on_state_update` callback、`on_state_update` 失敗安全（try/except）、`/debug` endpoint 整合測試（含 404、partial snapshot、schema 驗證）
- **Frontend vitest + @testing-library/react 基建首次引入**：5–8 個 component unit test 涵蓋 `Header`（兩種 route 行為）、`JobDebugRoute`（loading/404/error/empty）、`PipelineGraph`、`RetrievalView`、`PdfExportButton`
- **Playwright E2E**：3 條 critical flow — PDF 列印預覽（含 CJK 字型 snapshot）、live debug 即時更新、`/jobs/{invalid-id}` 顯 404

---

## 明確不做

| 項目 | 原因 |
|---|---|
| Prompt 編輯 UI | Prompt 已 file-based，vscode + git 已足夠（user 確認）|
| KB global exploration | Phase 2 預留（user 確認 per-job 優先）|
| Admin auth gate | 單人 side project，無須權限切分 |
| Job 歷史列表（`/jobs`）| Phase 2 預留 |
| design system 統一 | Phase 2 預留，本期維持現有 Tailwind 風格 |
| Server-side PDF rendering | `@media print` 已足夠，避免後端 PDF 依賴 |

---

## Phase 2 預留範圍（不在本次範圍）

- KB global exploration（Qdrant collection stats、Neo4j 圖譜瀏覽、測試 retrieval）
- Job 歷史列表 `GET /api/v1/jobs` + `/jobs` UI
- 介面風格統一（design system 決策、shadcn/ui 評估）

---

## Acceptance Criteria

### PDF Export (P0-A)
- [ ] 報告頁有「匯出 PDF」按鈕，點擊後觸發瀏覽器列印對話框或下載 PDF
- [ ] PDF 包含 ISO 8601 日期、水印、完整 gap 列表、executive summary
- [ ] 中文字型在 Docker container 內正確渲染（不亂碼）
- [ ] PDF 內不含互動元素（按鈕、可展開項）

### Job Detail Debug View (P0-B)
- [ ] 直接輸入 `/jobs/{有效 job_id}` 顯示 Debug 頁
- [ ] 顯示 4 個 agent 的 status / duration / retry count / error
- [ ] **Pipeline 進行中時 PipelineGraph 與 MessageLog 即時更新**（D2）
- [ ] Retriever 區塊以「per-feature → chunks list」分組顯示
- [ ] 每個 chunk 顯示 node_id、article、text、relevance_score
- [ ] 不顯示低分被丟棄的 chunks
- [ ] 無效 job_id 顯示 404 狀態
- [ ] WebSocket 斷線時 fall back snapshot polling（複用 AgentTrail 既有 fallback 邏輯）

### Backend
- [ ] `GET /api/v1/jobs/{id}/debug` 回傳完整 `JobDebugSnapshot`
- [ ] Pipeline 中途失敗時，已完成的中間結果仍可從 endpoint 取回（部分欄位為 None）
- [ ] **`on_state_update` callback 失敗時不阻塞 pipeline**（try/except + structlog warning）
- [ ] Orchestrator 不 import `job_store`（架構邊界 D3）

### Tests
- [ ] Backend: pytest 全綠 ≥ 160 passing（含 LRU、orchestrator callback、debug endpoint）
- [ ] Frontend: vitest 全綠 ≥ 8 component unit tests
- [ ] Playwright: 3 條 E2E 全綠（PDF / live debug / invalid id）

---

## 已知風險

| 風險 | 緩解 |
|---|---|
| React Router 首次引入會改動 `App.tsx` 架構 | 保留現有三態切換的所有邏輯，僅把 `appState` 改為由 `useNavigate` 驅動 |
| PDF `@media print` 中文字型在 Docker container 不可控 | 備案 `jsPDF` + 嵌入 Noto Sans CJK（5-10MB），先測 `@media print` 是否足夠 |
| 後端中間狀態擴充使 in-memory `Job` 物件增至 ~100KB | 設定 `JobStore` 容量上限（如 100 jobs），LRU 淘汰；本期不做 PostgreSQL 持久化 |
| Pipeline 中途失敗時部分欄位為 None | 前端 type 與 component 必須處理 optional 欄位，proposal 在 design.md 明確標註 |
| **`on_state_update` callback 失敗造成 silent failure** | Router callback wrapper 必須 try/except + structlog warning；callback 失敗絕不阻塞 pipeline（**Failure Mode T5**）|
| Scope 含 test infra 後檔案數 ~32-37 | Worktree 並行（Lane A backend / Lane B PDF / Lane C Header / Lane D test infra），降低牆鐘時間 |

---

## 依賴關係 與 並行策略

```
Lane A: Backend            ← 1 Job dataclass → 2 orchestrator callback → 3 /debug endpoint
Lane B: PDF Export         ← 4 React Router → 5 print.css + PdfExportButton
Lane C: Header refactor    ← 4 React Router → 7 Header useNavigate/useLocation
Lane D: Test infra setup   ← 8 vitest + playwright config（獨立）
```

**Execution order：**
1. 同時啟動 Lane A、Lane B（在 React Router 引入後）、Lane D
2. Lane B 完成後啟動 Lane C（避免兩者並行改 `App.tsx`）
3. Lane A 完成後啟動 Frontend Debug View（依賴 `/debug` endpoint）
4. 全部完成後並行收尾 backend test + frontend test

**衝突點：** Lane B + Lane C 都觸碰 `src/App.tsx`，必須序列（B 先 C 後）。其餘 lanes 模組路徑互不重疊。
