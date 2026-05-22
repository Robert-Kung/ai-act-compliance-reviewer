# TODOS

## ✅ Completed

### P0 — File-Based Prompt Externalization (shipped 2026-05-22 commit 7180701)

Prompts moved from Python source to `backend/app/prompts/*.md`; each module loads at startup with `INFO prompt_loaded` / `WARNING prompt_fallback` structlog observability. Hardcoded fallbacks trimmed to minimal stubs. DB-backed hot-reload explicitly deferred.

---

## Phase 2 — Deferred from `frontend-phase1`（2026-05-23 plan-eng-review）

### KB Global Exploration UI

**What:** Admin route `/admin/knowledge-base` 顯示 Qdrant collection stats（vectors 數、dense/sparse 設定）、Neo4j 節點 / 關係統計（按 label 分組），並可輸入 query 測試 retrieval。

**Why:** 目前要驗證 KB 健康度只能 docker exec 進去跑 cypher / qdrant API。有了 UI 就能快速確認 ingestion 是否正確、retrieval recall 是否符合預期。

**Context:** `frontend-phase1` 已決議只做 per-job retrieval 觀察（在 `/jobs/:id`）。Global 探索是更大的 scope，且依賴後端先新增 admin endpoints（`/admin/knowledge-base/stats`、`/admin/knowledge-base/search`）。

**Pros:** 加速 RAG 調校；獨立於單一 job 的整體健康觀察。
**Cons:** 需要新增至少 2 個 backend admin endpoints；前端要新增 admin route + auth 策略（單人用可以無 auth）。

**Depends on:**
- 後端 `/admin/knowledge-base/*` endpoints 設計與實作
- Phase 1 React Router 已引入

---

### Job History 列表

**What:** Route `/jobs`（複數）列出所有歷史 job — job_id、filename、status、created_at、gap 數量；點擊跳到 `/jobs/:id` debug 詳情頁。

**Why:** 目前 job_id 只在 upload response 拿到一次，沒記下就找不回。歷史對比（同份文件不同 prompt 版本的差異）需要列表入口。

**Context:** `frontend-phase1` 採 in-memory LRU 100 jobs，重啟即清。若要做 history 列表，可能需要 PostgreSQL 持久化（或先接受 in-memory「重啟前的歷史」）。

**Pros:** 歷史可追溯；對 prompt 調教階段的對比實驗有幫助。
**Cons:** 需要後端新增 `GET /api/v1/jobs` list endpoint；in-memory 重啟即清的局限需明示 UI。

**Depends on:**
- 後端新增 `GET /api/v1/jobs` list endpoint
- Phase 1 `/jobs/:id` route 已存在（可直接連結）
- 若需跨重啟保留歷史 → PostgreSQL 持久化（另一個獨立決策）

---

### Design System 統一

**What:** 統一介面風格 — 評估是否引入 shadcn/ui 或自建 design tokens；統整 button、card、chip、modal 等 primitive component；移除目前散落於各 component 的 ad-hoc Tailwind class 重複。

**Why:** 對外（法務 / 合規）介面要有一致的視覺品質感；side project 後期希望可發布到 demo 環境時不顯雜亂。目前 SplitView、AgentTrail、UploadArea、Header 各自手寫樣式，未來新增頁面時複用成本高。

**Context:** `frontend-phase1` 已決議**不**在本期加 shadcn/ui（Tailwind v4 相容性未穩）。Phase 2 需重新評估 — 屆時 shadcn 對 Tailwind v4 的官方支援可能已成熟。

**Pros:** 介面一致性；後續新功能開發速度提升；對外展示品質提升。
**Cons:** 需要全面盤點現有 component 並重構；shadcn vs 自建 token 是大決策。

**Depends on:**
- shadcn/ui 對 Tailwind v4 官方支援成熟（或決定自建 design tokens）
- Phase 1 結構穩定後再動全面重構
