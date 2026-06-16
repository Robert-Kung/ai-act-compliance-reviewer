# TODO — Backlog 索引

> 本檔記錄已知問題、刻意保留事項，以及未進入 proposal 的 Phase 2 預留範圍。
> 規劃排程時請以 OpenSpec proposal 為準（`openspec/changes/`），本檔僅作為 backlog 索引。

---

## 1. `frontend-phase1` spec 內未驗收項

### 1.1 Task 6.7 — PDF 手動跨瀏覽器測試
- Playwright 只覆蓋 Chromium
- 未驗證 Firefox / Safari 的 `@media print` + CJK 字型行為
- 建議：列入 manual QA checklist，下次 release candidate 時跑

### 1.2 Task 11.4 — 真實文件 end-to-end（瀏覽器目視部分待補）
2026-05-26 `rag-data-and-graph-alignment` ship 後，API 層 e2e 已驗證：
- ✅ 中文 fixture 完整 pipeline 跑通（17 features × 20 chunks，無 hard-fail）
- ✅ Multi-domain feature 各自獨立輸出（情緒感知子系統 = biometrics + employment）
- ✅ Retrieval `selection_reason` chip data 完整、`ComplianceGap.obligation_ids` 15/21 命中
- ⏳ 瀏覽器目視確認：`/jobs/{id}` debug view chip + 中文 PDF 渲染（acceptance 6.8）
- ⏳ 英文 fixture 召回率 ≥ 中文 95% 對照（acceptance 6.4）

**Fixture**：[tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md)。

---

## 2. Review 階段刻意保留現狀的事

| 項目 | 決議 | 原因 |
|---|---|---|
| `messageKey` 同毫秒 collision 時會 dedupe | 保留現狀 | 後端 ms 精度 timestamp，同 ms 同內容近乎必然真重複 |
| useJobDebug.test 的 `act()` warning | 不修 | 測試全綠，warning 來自 `vi.waitFor` 內 state update，社群 pattern 工程量大 |

---

## 3. 順帶發現、未處理的潛在改進

| 位置 | 問題 | 嚴重度 |
|---|---|---|
| [documents.py:109](backend/app/routers/documents.py#L109) | `task.add_done_callback(lambda t: t.exception() and logger.error(...))` — task 未完成時 `.exception()` 會 raise `InvalidStateError` | 低，pre-existing |
| [HomeRoute.tsx:21-37](src/routes/HomeRoute.tsx#L21-L37) | report polling 20×3s 後靜默放棄、UI 無提示 | 中，UX bug |
| [debug.py](backend/app/models/debug.py) `JobDebugSnapshot.messages` | 長跑 job 無分頁，理論上可無限增長 | 低，MVP 可接受 |

---

## 4. Pre-existing 已知狀態

- [test_config.py](backend/tests/unit/test_config.py)`::TestSettings::test_defaults` 失敗 — 環境變數 drift，非本期 scope。CI 跑測試時用 `--deselect` 排除。
- Git-Bash `curl -F "file=@..."` 上傳 markdown 會把 UTF-8 中文 byte 變 surrogate-escape；用 `httpx` / 前端 `fetch` 都沒事。**測試文件時用 Python 上傳**。

---

## 5. Phase 2 Backlog（未進入 proposal）

### 5.1 Job 持久化 + 完整紀錄（SQLite）

**What:** 將 `JobStore` 從 in-memory dict 換成 SQLite-backed，持久化 `Job` 的**全部欄位**：
- `report`（GapReport JSON）
- `messages`（list[AgentMessage] JSON）— 每個 agent 的進度訊息
- `state`（ComplianceState JSON）— LangGraph 中間 state（system_features、retrieval_results、compliance_gaps 等）
- metadata（status / created_at / completed_at / error / filename）

加 env flag `JOB_STORE_BACKEND=memory|sqlite` 切換 backend；對 router 完全透明（同 interface）。

**Why:** 目前 server 重啟，**所有歷史包含失敗 job 的 root cause trace 全沒**。`/jobs` list 頁面（Phase 1 in-flight, `add-jobs-list-page`）只能看「這次開機後」的 jobs；FAILED job 的 debug view 也跟著消失，事後追查只剩 docker stdout log（無結構化、無 rotation 也撐不久）。

**Context:** Phase 1 (`add-jobs-list-page`) 刻意只做 list + 頁面，明說不解決重啟丟資料問題。本條目是 Phase 2 主軸。

**Depends on:**
- `add-jobs-list-page` 已 archive（API contract 不變，前端零改動可承接）
- Schema 設計：jobs table（PK job_id），report/messages/state 用 JSON 欄位即可
- 評估是否要加 structlog FileHandler（程式內部 log，與 Job 紀錄是兩件事；屬輔助觀察）

**Pros:** 跨重啟歷史保留；FAILED job 事後 root cause；prompt 調教階段對比實驗可行。
**Cons:** Schema 演進需 migration 策略；ComplianceState 含 TypedDict + Pydantic 混合結構，序列化要小心。

---

### 5.2 KB Global Exploration UI

**What:** Admin route `/admin/knowledge-base` 顯示 Qdrant collection stats（vectors 數、dense/sparse 設定）、Neo4j 節點 / 關係統計（按 label 分組），並可輸入 query 測試 retrieval。

**Why:** 目前要驗證 KB 健康度只能 docker exec 進去跑 cypher / qdrant API。有了 UI 就能快速確認 ingestion 是否正確、retrieval recall 是否符合預期。

**Context:** `frontend-phase1` 已決議只做 per-job retrieval 觀察（在 `/jobs/:id`）。Global 探索是更大的 scope，且依賴後端先新增 admin endpoints（`/admin/knowledge-base/stats`、`/admin/knowledge-base/search`）。

**Pros:** 加速 RAG 調校；獨立於單一 job 的整體健康觀察。
**Cons:** 需要新增至少 2 個 backend admin endpoints；前端要新增 admin route + auth 策略（單人用可以無 auth）。

**Depends on:**
- 後端 `/admin/knowledge-base/*` endpoints 設計與實作

---

### 5.3 Design System 統一

**What:** 統一介面風格 — 評估是否引入 shadcn/ui 或自建 design tokens；統整 button、card、chip、modal 等 primitive component；移除目前散落於各 component 的 ad-hoc Tailwind class 重複。

**Why:** 對外（法務 / 合規）介面要有一致的視覺品質感；side project 後期希望可發布到 demo 環境時不顯雜亂。目前 SplitView、AgentTrail、UploadArea、Header 各自手寫樣式，未來新增頁面時複用成本高。

**Context:** `frontend-phase1` 已決議**不**在本期加 shadcn/ui（Tailwind v4 相容性未穩）。Phase 2 需重新評估 — 屆時 shadcn 對 Tailwind v4 的官方支援可能已成熟。

**Pros:** 介面一致性；後續新功能開發速度提升；對外展示品質提升。
**Cons:** 需要全面盤點現有 component 並重構；shadcn vs 自建 token 是大決策。

**Depends on:**
- shadcn/ui 對 Tailwind v4 官方支援成熟（或決定自建 design tokens）

---

### 5.4 其他預留（簡項）

- Server-side PDF rendering（目前 client-side `@media print`）
- Admin auth gate（單人用尚未需要，多人或公開 demo 前必加）
- Prompt 編輯 UI（DB-backed hot-reload，2026-05-22 prompt externalization 時刻意 defer）
- Email report delivery（寄到自己信箱，配合 5.1 持久化後才有意義）

---

## i18n 衍生 backlog（add-i18n-language-toggle eng review, 2026-06-16）

### Job/Report 跨 restart 持久化（另開 proposal）
- **What:** 把 job/report + 翻譯快取持久化進 Postgres。
- **Why:** 現 job_store 為 in-memory + LRU(100)，restart 全清空；外部意見指出「會 evict 的不算快取」。i18n 翻譯快取因此會不可預期地重算（重複 LLM 成本）。
- **現狀:** i18n MVP 接受「被 evict/restart 就重譯」的妥協；本功能不被它 block（job_store.py:56 注解已預告 Postgres）。
- **Depends on:** 無；但會改 job_store 的所有 setter/getter 與 reports route。
- **Start:** 設計 jobs/reports/report_translations 三表 + 取代 in-memory singleton。

### debug view agent trace 雙語化
- **What:** debug 頁面各 agent（retriever/analyzer/auditor）推理訊息也跟著語言切換。
- **Why:** 目前只切最終報告；trace 保持原語言。
- **取捨:** trace 是開發者/進階診斷用，翻譯成本高、價值低；chrome label 已翻，訊息內容維持原語。
- **Start:** 若要做，沿用 translator.py 對 AgentMessage.content 翻譯 + 快取，避免每次重算。
