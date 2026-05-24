# Design: Frontend Phase 1

**Change:** `frontend-phase1`
**Created:** 2026-05-22
**Status:** Draft

---

## Context

前端目前以單一 `App.tsx` 的 `useState` 三態（upload / processing / results）切換畫面，無 React Router、無路由可分享。Backend 中間狀態（system_features、retrieval_results、intended_purpose）在 LangGraph pipeline 結束後被 GC，`JobStore.Job` 僅保留最終 `GapReport` 與 `messages`。

兩個真實使用情境同時需要這個改動：
- 對外：法務 / 合規團隊需要 PDF 存檔，純前端問題
- 對內：單人 debug 需要可觀察 pipeline 中間狀態，需要 backend + frontend 同時動

---

## Goals / Non-Goals

**Goals：**
- 端到端 PDF Export（無 backend dependency）
- 新增 `/jobs/:job_id` route，顯示完整 pipeline debug 資訊
- Backend `Job` 擴充 + orchestrator hook + 單一 `/debug` endpoint
- React Router 首次引入，建立未來 Phase 2 的路由基礎

**Non-Goals：**
- Prompt 編輯 UI（vscode + git 已足）
- KB global exploration（Phase 2）
- Job 歷史列表 / 持久化（PostgreSQL 仍待 Phase 2 或之後）
- shadcn/ui 引入（Tailwind v4 相容問題、scope 過大）
- 重新設計 results 頁 SplitView（保留現有實作）

---

## Decisions

| # | 決定 | 選擇 | 理由 |
|---|---|---|---|
| D1 | PDF 實作方式 | `@media print` CSS 為主，`jsPDF` 為備案 | 無 npm dependency；備案僅在中文字型問題無法解決時啟用 |
| D2 | Job Detail 入口 | 純 URL 輸入 `/jobs/:id`，無從 results 頁跳轉的按鈕 | 對外介面保持乾淨；對內透過 URL 共享或書籤即可 |
| D3 | LangGraph 圖實作 | Tailwind + motion 自繪，不引入 d3 / reactflow / cytoscape | 第一版需求是靜態狀態圖，不需要互動 / zoom；引入專業圖形庫過度工程化 |
| D4 | Retrieved chunks 顯示範圍 | 只顯示送進 LLM 的 chunks（已通過 min_score 過濾） | 避免資訊爆炸；被丟棄的 chunks 留待 Phase 2 加 toggle |
| D5 | Debug API 切分 | 單一 `GET /api/v1/jobs/{id}/debug` | Payload 預估 80–100KB，單頁載入一次即可；分多 API 徒增 RTT |
| D6 | Backend 中間狀態儲存 | 擴充現有 in-memory `Job` dataclass，不引入 PostgreSQL | 維持單一資料層；Phase 2 再評估持久化 |
| ~~D7~~ | ~~Orchestrator hook 寫入點~~ | **改為 D7'**（plan-eng-review D3） | — |
| D7' | Backend hook 設計 | `run_compliance_job()` 擴充 `on_state_update` callback；orchestrator **不直接 import `job_store`**；router 在 `documents.py` 註冊 callback 呼叫 `job_store.set_state(...)` | 既有 `on_message` callback pattern 已運作良好；orchestrator 維持 LangGraph 純函數性、未來 DB layer 切換不會牽動 orchestrator |
| D8 | UI design system 抉擇 | 維持現有 Tailwind v4 + lucide-react + motion，不加 shadcn/ui | shadcn 官方仍主要支援 Tailwind v3，v4 相容性風險不值得本期承擔 |
| D9 | Route 設計 | `/` = upload+processing+results，`/jobs/:id` = debug | 單一 route 內保留現有三態 SPA 邏輯；debug 為獨立 route |
| D10 | PDF 內容範圍 | executive summary + 完整 gaps + references + 水印 + 日期，不含互動元素 | 與 results 頁差異：不可展開、不可篩選；目的是存檔與分享 |
| D11 | Job 與 ComplianceState 重複（plan-eng-review D4）| `Job` 改為持有單一 `state: Optional[ComplianceState]` 欄位，**不重複 6 個欄位** | 唯一真實來源；未來 `ComplianceState` 增刪欄位只需改一處；DRY 原則 |
| D12 | Live debug WebSocket（plan-eng-review D2）| JobDebugRoute 訂閱現有 `/ws/v1/agents/status/{job_id}` | AgentTrail 已驗證 WebSocket 狀態機可行；複用既有後端 endpoint；Phase 2 才支援是錯誤決定（事後 snapshot 等於驗屍）|
| D13 | Header reset 行為（plan-eng-review D5）| `Header.tsx` 內化 `useNavigate` + `useLocation`，`onReset` 改 optional callback | Component 自包足；未來新增 route 時 Header 無需改動 |
| D14 | Test 覆蓋（plan-eng-review D6）| Full boil-the-lake：backend 補齊 + frontend vitest 基建 + Playwright E2E（3 條） | CLAUDE.md「Well-tested code is non-negotiable」；AI 完成成本與 happy-path 差距小 |
| D15 | Callback 失敗安全（Failure Mode T5）| `on_state_update` callback 在 router 包 try/except + structlog warning；**callback 失敗絕不阻塞 pipeline** | 否則新增的 callback 是 silent failure 來源，破壞 pipeline robustness |

---

## Data Model

### Backend: `Job` dataclass 擴充（D11）

```python
@dataclass
class Job:
    # 既有欄位
    job_id: str
    filename: str
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    report: Optional[GapReport] = None
    messages: list[AgentMessage] = field(default_factory=list)

    # 新增單一欄位：直接持有 ComplianceState TypedDict（partial 亦可）
    state: Optional[ComplianceState] = None
```

> **唯一真實來源（D11）：** `ComplianceState` 已定義所有 pipeline 中間欄位，`Job` 不再重複。
> Router 在 `on_state_update` callback 內呼叫 `await job_store.set_state(job_id, partial_state)` 寫入，pipeline 進行中 `state` 隨 agent 完成逐步累積。
> Pipeline 失敗時 `state` 為部分狀態（已完成的 agent 欄位已填、未完成的 agent 欄位仍為初始值或 None）。

### Backend: `JobDebugSnapshot`（API 邊界序列化模型）

```python
class JobDebugSnapshot(BaseModel):
    job_id: str
    filename: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime]
    error: Optional[str]

    # 從 Job.state 解構（pydantic 自動驗證 + 序列化）
    system_features: Optional[list[SystemFeature]]
    intended_purpose: Optional[str]
    retrieval_results: Optional[dict[str, list[LegalChunk]]]
    compliance_gaps: Optional[list[ComplianceGap]]
    final_report: Optional[GapReport]

    # Pipeline 觀察
    messages: list[AgentMessage]
    iteration_count: int
    context_retry_count: int

    @classmethod
    def from_job(cls, job: Job) -> "JobDebugSnapshot":
        """從 Job + Job.state 組裝。Job.state is None 時所有中間欄位為 None。"""
        s = job.state or {}
        return cls(
            job_id=job.job_id,
            filename=job.filename,
            status=job.status,
            created_at=job.created_at,
            completed_at=job.completed_at,
            error=job.error,
            system_features=s.get("system_features"),
            intended_purpose=s.get("intended_purpose"),
            retrieval_results=s.get("retrieval_results"),
            compliance_gaps=s.get("compliance_gaps"),
            final_report=s.get("final_report"),
            messages=job.messages,
            iteration_count=s.get("iteration_count", 0),
            context_retry_count=s.get("context_retry_count", 0),
        )
```

### Backend: Orchestrator callback 擴充（D7' + D15）

```python
# orchestrator.py
StateUpdateCallback = Callable[[dict], Awaitable[None]]

async def run_compliance_job(
    job_id: str,
    document_text: str,
    filename: str,
    on_message: Optional[MessageCallback] = None,
    on_state_update: Optional[StateUpdateCallback] = None,  # NEW
) -> GapReport:
    ...
    async for state_update in compliance_pipeline.astream(initial_state):
        final_state = state_update
        # 既有：broadcast messages
        if on_message:
            for node_name, node_output in state_update.items():
                if isinstance(node_output, dict) and "messages" in node_output:
                    for msg in node_output["messages"]:
                        if isinstance(msg, AgentMessage):
                            await on_message(msg)
        # NEW：每個 agent step 把 partial state 廣播
        if on_state_update:
            for node_name, node_output in state_update.items():
                if isinstance(node_output, dict):
                    await on_state_update(node_output)
```

```python
# documents.py router — 註冊 callback 並包覆 try/except（D15）
async def _on_state_update_safe(job_id: str, partial: dict):
    """Callback safety: 失敗絕不阻塞 pipeline，僅 log warning。"""
    try:
        await job_store.merge_state(job_id, partial)
    except Exception as e:
        logger.warning("on_state_update_failed", job_id=job_id, error=str(e))

# 啟動 job 時:
await run_compliance_job(
    job_id, text, filename,
    on_message=lambda msg: _on_message_to_ws(job_id, msg),
    on_state_update=lambda partial: _on_state_update_safe(job_id, partial),
)
```

### Frontend: `JobDebugSnapshot` TypeScript 型別

於 `src/types/debug.ts` 新增（與 backend pydantic 模型對齊）。前端組件以 optional 欄位處理。

---

## API Contract

### `GET /api/v1/jobs/{job_id}/debug`

**Response 200：**

```json
{
  "job_id": "string",
  "filename": "string",
  "status": "DONE | RUNNING | FAILED | QUEUED",
  "created_at": "ISO 8601",
  "completed_at": "ISO 8601 | null",
  "error": "string | null",
  "system_features": [...] | null,
  "intended_purpose": "string | null",
  "retrieval_results": {
    "feature_name_1": [
      {"node_id": "...", "article": "...", "text": "...", "relevance_score": 0.0, "related_nodes": []}
    ]
  } | null,
  "compliance_gaps": [...] | null,
  "final_report": {...} | null,
  "messages": [...],
  "iteration_count": 0,
  "context_retry_count": 0
}
```

**Response 404：** Job 不存在

---

## Component Architecture

### 新增檔案

```
src/
├── routes/                       ← 新增目錄
│   ├── HomeRoute.tsx             ← 包裝現有 upload+processing+results 三態
│   └── JobDebugRoute.tsx         ← 新增 /jobs/:job_id（含 WebSocket live update D12）
├── components/
│   ├── debug/                    ← 新增子目錄
│   │   ├── PipelineGraph.tsx     ← LangGraph 靜態圖
│   │   ├── AgentNodeCard.tsx     ← 單一 agent 節點（含 status / duration）
│   │   ├── RetrievalView.tsx     ← per-feature chunks
│   │   ├── ChunkCard.tsx         ← 單一 chunk 顯示
│   │   └── MessageLog.tsx        ← 完整 message timeline
│   └── PdfExportButton.tsx       ← PDF 匯出觸發（在 SplitView 內）
├── types/
│   └── debug.ts                  ← JobDebugSnapshot 型別
└── styles/
    └── print.css                 ← @media print 規則

tests/                            ← 新增（D14 — Frontend test 基建首次引入）
├── unit/
│   ├── Header.test.tsx           ← 兩種 route 行為驗證（D13）
│   ├── JobDebugRoute.test.tsx    ← loading / 404 / error / empty
│   ├── PipelineGraph.test.tsx    ← 4 agent rendering + retry edge
│   ├── RetrievalView.test.tsx    ← per-feature grouping + collapse
│   ├── PdfExportButton.test.tsx  ← window.print mock
│   └── setup.ts                  ← vitest setup（happy-dom + @testing-library）
└── e2e/                          ← Playwright（D14）
    ├── pdf-export.spec.ts        ← PDF 列印預覽 + CJK snapshot
    ├── live-debug.spec.ts        ← 進行中 job WebSocket live update
    └── invalid-job.spec.ts       ← /jobs/{invalid-id} → 404

vitest.config.ts                  ← 新增
playwright.config.ts              ← 新增
```

### 改動檔案

```
src/App.tsx                       ← 改為 React Router 版（保留三態邏輯到 HomeRoute）
src/main.tsx                      ← 包 BrowserRouter
src/components/Header.tsx         ← 內化 useNavigate + useLocation（D13）
src/components/SplitView.tsx      ← 嵌入 PdfExportButton + 標記不可印元素
package.json                      ← 加 react-router-dom + vitest + @testing-library/react + playwright
```

### Backend 改動

```
backend/app/services/job_store.py        ← Job 加單一 state: Optional[ComplianceState] 欄位（D11）
                                            + set_state() / merge_state() 方法
                                            + LRU eviction（max_jobs=100，僅 DONE/FAILED 可 evict）
backend/app/services/orchestrator.py     ← run_compliance_job 加 on_state_update callback（D7'）
backend/app/models/debug.py              ← 新增 JobDebugSnapshot pydantic 模型 + from_job classmethod
backend/app/routers/documents.py         ← 註冊 on_state_update callback（包 try/except，D15）
                                            + 新增 GET /api/v1/jobs/{id}/debug endpoint
```

### Frontend Live WebSocket（D12）

`JobDebugRoute.tsx` 的 WebSocket 邏輯複用 `AgentTrail.tsx`：

1. **mount 時**：先 fetch `/api/v1/jobs/{id}/debug` 一次拿到 baseline snapshot
2. **如果 `status === RUNNING`**：開啟 `/ws/v1/agents/status/{job_id}` 訂閱
3. **WebSocket message 進來**：更新本地 state（PipelineGraph + MessageLog）
4. **status 變 DONE/FAILED**：關閉 WebSocket，最後再 fetch 一次拿到最終 snapshot（含 `retrieval_results`、`compliance_gaps`）
5. **WebSocket 斷線**：fall back 到 5s 輪詢 `/debug` endpoint（複用 AgentTrail fallback 邏輯）

---

## 渲染策略：LangGraph 靜態圖

第一版以純 Tailwind + flex/grid layout 繪製 4 個 agent 節點，水平排列，節點之間用 SVG path（或 CSS border）連線。每個節點顯示：

```
┌──────────────┐
│ Icon  Name   │
│ ●  DONE 4.2s │  ← status chip + duration
│ retry: 0     │
└──────────────┘
```

Edge 標示在節點之間：`Retriever → Auditor` 若有 `context_retry_count > 0` 則箭頭加紅色 + 文字「retry x1」。

---

## 渲染策略：Per-feature Retrieved Chunks

```
[ Feature: "LLM Chat Engine" — 3 chunks ]
  ┌─────────────────────────────────────┐
  │ art-13 — Article 13                 │
  │ score: 0.78                         │
  │ "Transparency obligations for..."   │
  └─────────────────────────────────────┘
  ┌─────────────────────────────────────┐
  │ art-50 — Article 50                 │
  │ score: 0.65                         │
  │ "Providers shall ensure..."         │
  └─────────────────────────────────────┘
```

Feature 預設展開；可點擊摺疊（避免過長 feature list 時太擁擠）。

---

## PDF 實作

`src/styles/print.css`：

```css
@media print {
  @page { size: A4; margin: 20mm; }
  body { font-family: "Noto Sans CJK TC", serif; }
  .no-print { display: none !important; }
  .page-break { page-break-after: always; }
  .pdf-only { display: block !important; }
}
@media screen {
  .pdf-only { display: none; }
}
```

`SplitView` 在 PDF 模式下：
- 隱藏 split view 的右側 legal panel（`.no-print`）
- 隱藏所有可互動元素（按鈕、tab）
- 顯示頁首（系統名稱、日期、job ID）與頁尾（水印 + disclaimer）

中文字型 fallback：先用 system fonts；如果 Docker container 無 CJK 字型，加入 `Noto Sans CJK` Web Font（CDN 或 vendored）。

---

## 風險與緩解

| 風險 | 緩解 |
|---|---|
| ~~Backend hook 寫入點忘記更新~~ | 改為 callback pattern（D7'），orchestrator 在 `astream` loop 自動廣播每個 state_update，無需手動加 hook |
| **`on_state_update` callback 失敗 → silent failure** | Router 包 try/except + structlog warning（D15）；pipeline 不阻塞；regression test 覆蓋此情境 |
| In-memory Job 物件記憶體增長 | `JobStore` 加入 max 容量（100）+ LRU eviction（只 evict DONE/FAILED），本期實作 |
| React Router 引入後 hot-reload 行為變動 | 使用 `BrowserRouter`，Vite 自帶 HMR 支援 Router；測試確認 |
| PDF 中文字型 Docker container 未內建 | 備案：在 `Dockerfile.frontend` 加 `fonts-noto-cjk` 套件；playwright snapshot test 驗證 |
| Pipeline 失敗時部分欄位 None | 前端組件以 `?.` optional chaining + 空狀態 UI 處理；vitest 覆蓋 partial state rendering |
| WebSocket 在 `/jobs/:id` 斷線 | Fall back 到 5s 輪詢 `/debug` endpoint（複用 AgentTrail 既有 fallback）|
| 同 job 多 tab 開 `/jobs/:id` | JobStore subscribers list 已支援多訂閱者；regression test 覆蓋 |

---

## Test Strategy（D14 — Full boil-the-lake）

### Backend（pytest，在 Docker container 內跑）

| 區塊 | 新增 / 修改 test |
|---|---|
| `test_job_store.py` | LRU eviction（容量滿時最舊 DONE/FAILED 先 evict、RUNNING 保留）；`set_state` / `merge_state` 行為；schema migration（Job 加 `state` 後既有 test 不破）|
| `test_orchestrator.py` | `on_state_update` callback 被呼叫的時機與內容；callback 拋例外時 pipeline 仍完成（D15 regression test）|
| `tests/integration/test_debug_endpoint.py` | 200 含 partial snapshot、200 含 final snapshot、404 missing、schema 驗證 |

驗收：`docker compose exec backend python -m pytest tests/` 全綠，總數 ≥ 160（從目前 148 加 12+）

### Frontend Unit（vitest + @testing-library/react + happy-dom）

| Component | 覆蓋 |
|---|---|
| `Header.test.tsx` | 在 `/` route 點 logo → reset SPA state；在 `/jobs/:id` route 點 logo → `navigate('/')`（D13）|
| `JobDebugRoute.test.tsx` | loading、404、5xx error、empty `state`、partial `state` rendering |
| `PipelineGraph.test.tsx` | 4 agents render；status chip 對應；retry edge 紅色標記 |
| `RetrievalView.test.tsx` | per-feature grouping；collapse toggle；`retrieval_results === null` empty state |
| `PdfExportButton.test.tsx` | 點擊呼叫 `window.print()` |

驗收：`npm run test` 全綠

### Frontend E2E（Playwright，跑於 docker compose up 後）

| Spec | Critical flow |
|---|---|
| `pdf-export.spec.ts` | 完成分析 → 點「匯出 PDF」→ 列印預覽含 CJK 字元（snapshot 比對 baseline PNG）|
| `live-debug.spec.ts` | 啟動 job → 立刻開 `/jobs/{id}` → PipelineGraph 在 pipeline 進行中持續更新 |
| `invalid-job.spec.ts` | `/jobs/nonexistent-id` → 顯示「Job not found」狀態 |

驗收：`npm run test:e2e` 全綠

### Test Plan Artifact（給 `/qa` 消費）

於 implementation 階段寫入 `~/.gstack/projects/{slug}/{user}-master-eng-review-test-plan-{datetime}.md`，列出 affected routes / key interactions / edge cases / critical paths。

---

## Open Questions（implementation 時釐清）

1. PDF 是否需要分頁標頭 / 頁碼？（建議：頁碼是；標頭只在第一頁）
2. ~~JobStore LRU eviction policy 是否在本期實作~~ ✅ **已決議：本期實作**（plan-eng-review）
3. ~~`/jobs/:id` 是否要支援尚在進行中的 job？~~ ✅ **已決議：本期實作 WebSocket live update（D12）**，斷線 fallback 到 5s 輪詢
