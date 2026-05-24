# Tasks: Frontend Phase 1

**Change:** `frontend-phase1`
**Created:** 2026-05-22
**Updated:** 2026-05-23 (post plan-eng-review — D1 ~ D6 + Failure Mode T5)
**Source:** design.md + proposal.md + plan-eng-review 決議

---

## Parallelization Lanes

執行時可開 4 個 worktree 並行（詳 proposal.md「依賴關係 與 並行策略」）：

| Lane | 內容 | 主要 modules |
|---|---|---|
| **A** | Backend（serial） | `backend/app/services/job_store.py`, `orchestrator.py`, `routers/documents.py`, `models/debug.py` |
| **B** | PDF Export（serial after #4） | `src/styles/print.css`, `src/components/PdfExportButton.tsx`, `src/components/SplitView.tsx` |
| **C** | Header refactor（after Lane B 改完 App.tsx） | `src/components/Header.tsx` |
| **D** | Test infra setup（獨立） | `vitest.config.ts`, `playwright.config.ts`, `tests/setup.ts` |

---

## 1. Backend — Job dataclass + LRU（Lane A）

- [x] 1.1 修改 `backend/app/services/job_store.py`：`Job` dataclass 新增**單一**欄位 `state: Optional[ComplianceState] = None`（D11 — 不複製 ComplianceState 的 6 個欄位）
- [x] 1.2 新增 `JobStore.set_state(job_id, state)` 完整覆蓋；`JobStore.merge_state(job_id, partial)` 部分更新（合併 dict）
- [x] 1.3 在 `JobStore.__init__` 加 `max_jobs=100` 參數；新增 LRU eviction（按 `completed_at` 排序，只 evict status DONE/FAILED）
- [x] 1.4 為 LRU + set_state + merge_state 寫 unit test：`backend/tests/unit/test_job_store.py` 加測（含 RUNNING 不可 evict 的 regression test）

## 2. Backend — Orchestrator on_state_update Callback（Lane A）

- [x] 2.1 修改 `backend/app/services/orchestrator.py`：定義 `StateUpdateCallback = Callable[[dict], Awaitable[None]]`
- [x] 2.2 `run_compliance_job(...)` 函式簽章加 `on_state_update: Optional[StateUpdateCallback] = None`
- [x] 2.3 在 `astream` loop 內，每個 `state_update` 廣播給 `on_state_update`（與既有 `on_message` 平行運作）
- [x] 2.4 **Orchestrator 不 import job_store**（D3 — 維持 callback pattern 邊界）
- [x] 2.5 為 `on_state_update` 寫 unit test：callback 被呼叫的時機與 partial state 內容

## 3. Backend — Callback Safety + Debug Endpoint（Lane A）

- [x] 3.1 修改 `backend/app/routers/documents.py`：建立 `_on_state_update_safe(job_id, partial)` 包覆 `await job_store.merge_state(job_id, partial)` 於 try/except 內，例外時呼叫 `logger.warning("on_state_update_failed", ...)`（**D15 — callback 失敗絕不阻塞 pipeline**）
- [x] 3.2 啟動 job 時把 `_on_state_update_safe` 註冊為 `on_state_update` callback
- [x] 3.3 為 callback 失敗寫 regression test：mock `merge_state` 拋例外，驗證 pipeline 仍完成且 `final_report` 回傳正常
- [x] 3.4 新增 `backend/app/models/debug.py`：`JobDebugSnapshot` pydantic 模型 + `from_job(job: Job)` classmethod（從 `Job.state` 解構各欄位）
- [x] 3.5 在 `backend/app/routers/documents.py` 新增 `GET /api/v1/jobs/{job_id}/debug` endpoint，回傳 `JobDebugSnapshot.from_job(job)`；missing id → 404
- [x] 3.6 整合測試 `backend/tests/integration/test_debug_endpoint.py`：200 partial snapshot / 200 final snapshot / 404 missing id / schema 驗證

## 4. Frontend — React Router 引入（Lane B + C 共同前置）

- [x] 4.1 `package.json` 加入 `react-router-dom@^7`（前期）+ `vitest`、`@vitest/ui`、`@testing-library/react`、`happy-dom`、`@playwright/test`（D14）
- [x] 4.2 `src/main.tsx` 包覆 `<BrowserRouter>`
- [x] 4.3 新增 `src/routes/HomeRoute.tsx`，移入現有 `App.tsx` 的 upload+processing+results 三態切換邏輯（保持行為不變）
- [x] 4.4 新增 `src/routes/JobDebugRoute.tsx` 骨架（initial fetch + loading + 404 + error states）
- [x] 4.5 改寫 `src/App.tsx` 為 `<Routes>` 包裝（`/` → HomeRoute，`/jobs/:job_id` → JobDebugRoute）
- [x] 4.6 確認 `docker compose up frontend` 與 `npm run dev` 正常 hot-reload，三畫面行為 regression-free

## 5. Frontend — JobDebugRoute WebSocket Live Update（D12 — Lane A 完成後）

- [x] 5.1 新增 `src/types/debug.ts`：`JobDebugSnapshot`、`SystemFeature`、`LegalChunk`、`ComplianceGap` TS 型別（與 backend pydantic 對齊）
- [x] 5.2 `JobDebugRoute.tsx` mount 時 fetch `/api/v1/jobs/{id}/debug` 拿 baseline snapshot
- [x] 5.3 若 `status === RUNNING`，開啟 `/ws/v1/agents/status/{job_id}` WebSocket；hook 抽出為 `src/hooks/useJobDebug.ts`
- [x] 5.4 WebSocket message 進來時更新本地 state，PipelineGraph + MessageLog 即時 re-render
- [x] 5.5 `status` 變 DONE/FAILED：關閉 WebSocket，最後 fetch 一次 `/debug` 拿完整最終 snapshot
- [x] 5.6 WebSocket 斷線：fall back 到 5s 輪詢 `/debug` endpoint
- [x] 5.7 `src/components/debug/AgentNodeCard.tsx`：顯示 icon / name / status chip / duration / retry count / error detail
- [x] 5.8 `src/components/debug/PipelineGraph.tsx`：4 agent 水平排列；ChevronRight 連線；retry edge 標紅（不引入 d3/reactflow）
- [x] 5.9 `src/components/debug/ChunkCard.tsx`：顯示 node_id / article / text / relevance_score
- [x] 5.10 `src/components/debug/RetrievalView.tsx`：以 feature_name 分組，可摺疊；empty state（`retrieval_results === null`）
- [x] 5.11 `src/components/debug/MessageLog.tsx`：完整 timeline，timestamp 升序

## 6. Frontend — PDF Export（Lane B）

- [x] 6.1 新增 `src/styles/print.css`：`@page A4 / margin 20mm`、`.no-print`、`.pdf-only`、`.page-break` 規則
- [x] 6.2 `src/index.css` 引入 `print.css`
- [x] 6.3 新增 `src/components/PdfExportButton.tsx`：點擊呼叫 `window.print()`
- [x] 6.4 `src/components/SplitView.tsx` 嵌入 `PdfExportButton`；右側 legal panel、互動按鈕標 `.no-print`
- [x] 6.5 加入 `.pdf-only` 頁首（系統名稱 + ISO 8601 日期 + job_id）與頁尾（水印 + disclaimer）
- [x] 6.6 在 `Dockerfile.frontend` 加 `apk add --no-cache font-noto-cjk`（alpine 套件名與 debian 不同）
- [ ] 6.7 手動跨瀏覽器測試（Chrome / Firefox / Safari）— layout 不破版、中文無亂碼（Playwright pdf-export.spec 已自動驗證 CJK 渲染）

## 7. Frontend — Header Refactor（Lane C，after Lane B 改完 App.tsx）

- [x] 7.1 修改 `src/components/Header.tsx`：內部 `useNavigate()` + `useLocation()`（D13）
- [x] 7.2 在 `/` route 點 logo → 既有 reset 行為（透過 optional `onReset` prop）
- [x] 7.3 在 `/jobs/:id` route 點 logo → `navigate('/')`
- [x] 7.4 `onReset` prop 改為 optional callback；HomeRoute 仍傳，JobDebugRoute 不傳

## 8. Frontend — Test Infrastructure（Lane D，獨立並行）

- [x] 8.1 新增 `vitest.config.ts`：設定 happy-dom、`tests/setup.ts`、coverage（v8）
- [x] 8.2 新增 `tests/setup.ts`：`@testing-library/jest-dom` 註冊、`window.matchMedia` mock
- [x] 8.3 新增 `playwright.config.ts`：base URL（host 用 `:3079`，container 內 `PW_BASE_URL=http://localhost:3000`）、Chromium、retries=1、launchOptions 指向 alpine 系統 chromium
- [x] 8.4 `package.json` 加 scripts：`"test"`/`"test:watch"`/`"test:ui"`/`"test:coverage"`/`"test:e2e"`
- [x] 8.5 README 加一段「Frontend Tests」說明

## 9. Frontend Unit Tests（D14，after Lane A/B/C 各自完成對應 component）

- [x] 9.1 `tests/unit/Header.test.tsx`：分別 mock `useLocation` 為 `/` 與 `/jobs/abc`，斷言點 logo 行為差異（reset SPA vs navigate）+ 無 onReset 不爆
- [x] 9.2 `tests/unit/JobDebugRoute.test.tsx`：fetch mock 回 200/404/5xx + network error，loading / error / empty state rendering
- [x] 9.3 `tests/unit/PipelineGraph.test.tsx`：4 agents render；不同 status chip；retry edge 紅色標記
- [x] 9.4 `tests/unit/RetrievalView.test.tsx`：per-feature grouping；collapse toggle；`retrieval_results === null/{}` empty state
- [x] 9.5 `tests/unit/PdfExportButton.test.tsx`：spy `window.print`，點擊後呼叫
- [x] 9.6 `tests/unit/useJobDebug.test.ts`：mock fetch + WebSocket，覆蓋 terminal/non-terminal/notFound/error/ping/close

## 10. Frontend E2E Tests（D14，full pipeline 可跑後）

- [x] 10.1 `tests/e2e/pdf-export.spec.ts`：route-stub upload+reports → 點「匯出 PDF」→ window.print spy 觸發；CJK 內容（透明度義務未揭露）渲染
- [x] 10.2 `tests/e2e/live-debug.spec.ts`：route-stub 連續兩次 /debug（RUNNING → DONE）→ PipelineGraph 4 agent + 5s 輪詢後 4.2s duration 即時顯示（D12 signal）
- [x] 10.3 `tests/e2e/invalid-job.spec.ts`：訪問 `/jobs/nonexistent-id` → 「Job not found」標題顯示

## 11. 驗收

- [x] 11.1 Backend pytest：`docker compose exec backend python -m pytest tests/` → **169 passed / 1 failed**（`test_config.py::test_defaults` 是 pre-existing env drift，未在本期 scope 內，fails on baseline f598b84 前的 commit 即如此）
- [x] 11.2 Frontend vitest：`docker compose exec frontend npx vitest run` → **28 passed**（≥ 8 目標達成）
- [x] 11.3 Playwright：`docker compose exec frontend sh -lc "npx playwright test"` → **3 passed** (~11s, stable across 3 consecutive runs)
- [ ] 11.4 跑一份真實文件 end-to-end（需有 LLM key + 已 ingest KB；本期 Qdrant/Neo4j 在乾淨環境，要 ingest 後才能跑）：
  - [ ] 完成後 `/jobs/{id}` 正確顯示 4 個 agent + retrieval + messages
  - [ ] 進行中 `/jobs/{id}` 即時更新（D12）
  - [ ] 結果頁「匯出 PDF」中文渲染正常
- [x] 11.5 失敗情境：integration test `test_debug_returns_partial_snapshot_for_running_job` + `test_debug_falls_back_to_job_report_when_state_missing_final` 涵蓋 partial state（手動 end-to-end 留待 11.4）
- [x] 11.6 Callback safety：`test_d15_callback_safety_pipeline_completes_when_merge_state_raises` D15 regression 通過
