# Proposal: Multi-Agent Quality Enhancement

**Change:** `multi-agent-quality`
**Created:** 2026-05-20
**Updated:** 2026-05-21
**Status:** Reviewed — Ready to implement (P1+P2)

---

## 目標

將 Agent 的 system prompt 從硬寫在程式碼中遷移至 DB/Config，支援 runtime 熱更新，並清理跨 Agent 重複的技術債。

> **注意：** 以下項目已在 `agent-flow-overhaul` 中完成，本 proposal 不重複處理：
> - ~~Prompt injection 防禦（`<doc>` / `<System_Feature>` XML boundary markers）~~ ✅
> - ~~`needs_more_context` 改為 structured boolean field~~ ✅
> - ~~Retry 計數器拆分（`context_retry_count` 獨立）~~ ✅
> - ~~AgentTrail ERROR 狀態顯示~~ ✅

---

## 背景與動機

目前 4 個 Agent 的 system prompt 硬寫在 Python 原始碼中（`analyzer.py`、`auditor.py`、`synthesizer.py`），要調整 prompt 行為必須修改程式碼並重新部署。此外，overhaul 後有數個 DRY 違反需要修正，否則後續維護成本持續累積。

---

## 範圍

### 做什麼

**P0 — Prompt DB/Config 熱更新**
- 在 PostgreSQL（`guardian` DB）新增 `agent_prompts` table：
  - 欄位：`agent_name`, `version`, `system_prompt`, `created_at`, `is_active`
- 後端啟動時從 DB 載入 active prompt；若 DB 無記錄則 fallback 到程式碼中的預設值
- 新增 `GET/PUT /api/v1/admin/agents/{agent_name}/prompt` endpoints，支援熱更新（不重啟服務）
- Prompt version 管理：每次更新新增版本記錄，可查詢歷史與回滾
- 受影響的 Agent：`system-analyzer`、`compliance-auditor`（micro + topology）、`report-synthesizer`

**P1 — DRY 技術債清理**

以下重複模式在 overhaul 後遺留，統一抽取為 shared helpers：

| 問題 | 位置 | 修法 |
|---|---|---|
| JSON markdown-strip + `json.loads` 重複 4 處 | `analyzer.py`, `auditor.py`×2, `synthesizer.py` | 抽取 `_parse_llm_json(content: str) -> Any` |
| `_ANNEX_III_DOMAINS` set 獨立定義 3 次 | `analyzer.py`, `retriever.py`, `synthesizer.py` | 移至 `app/config/constants.py`，各處 import |
| `LegalReference` 建構（含 field-filter）重複 2 處 | `auditor.py` micro-audit + topology-audit | 抽取 `_build_legal_reference(r: dict) -> LegalReference \| None` |

**P2 — Named Constants**

目前 magic numbers 散落各處，改為 module-level 具名常數：

| 常數 | 位置 | 現狀 |
|---|---|---|
| `MAX_CONCURRENT_LLM_CALLS = 5` | `orchestrator.py`, `auditor.py` | `asyncio.Semaphore(5)` 各寫各的 |
| `MAX_CHUNK_CHARS = 400` | `auditor.py` | `_MAX_CHUNK_CHARS = 400`（已是常數，移至 config） |
| `MAX_LEGAL_CHARS = 6000` | `auditor.py` | 同上 |
| `MAX_GAPS_IN_REPORT = 20` | `synthesizer.py` | `gaps[:20]` |
| `MAX_SUGGESTION_CHARS = 80` | `synthesizer.py` | `g.suggestion[:80]` |

### 不做什麼

- 不更換 LangGraph 架構
- 不加入 A/B testing prompt framework
- 不做完整 red-team hardening（需獨立 security review）
- Admin UI 頁面移至 `frontend-improvements` proposal

---

## Acceptance Criteria

- [ ] Agent system prompt 可透過 `PUT /api/v1/admin/agents/{name}/prompt` 修改，無需重啟後端
- [ ] DB 無記錄時 fallback 至程式碼預設 prompt，服務正常啟動
- [ ] `_parse_llm_json()` helper 統一使用，無重複 JSON parse 邏輯
- [ ] `_ANNEX_III_DOMAINS` 只定義於 `app/config/constants.py`
- [ ] Semaphore(5) 改為 `MAX_CONCURRENT_LLM_CALLS` 常數，analyzer / auditor / retriever 一致
- [ ] 現有 122 tests 全數通過

---

## 技術邊界

- Prompt 儲存：PostgreSQL `guardian` DB，新增 `agent_prompts` table
- 後端 API：`/api/v1/admin/agents` CRUD endpoints
- Shared helpers：`app/services/llm_utils.py`（新增）
- Shared constants：`app/config/constants.py`（新增）
- 不需要新增外部服務

---

## 已知風險

| 風險 | 緩解方式 |
|---|---|
| Prompt 熱更新可能讓 LLM 行為改變，影響現有 report 格式 | API 提供 dry-run 模式，可用測試文件預覽輸出再正式儲存 |
| DB 連線失敗時 prompt 載入失敗 | Startup 時 fallback 至 hardcoded default；log warning |

---

## Review Decisions (2026-05-22 plan-eng-review)

| 決策 | 結果 |
|---|---|
| P0 scope | 修改為 file-based prompts（app/prompts/*.md），不做 DB/CRUD/hot-reload。Analyzer prompt 含 {taxonomy_block} 需 .format() |
| P0 shipping | 拆為獨立 follow-on ticket（見 TODOS.md）|
| constants 位置 | 延伸 app/constants.py（非新建 app/config/constants.py）|
| _parse_llm_json 回傳 | 失敗時回傳 None；各 call site 自行處理 fallback |
| Semaphore 常數 | 拆為兩個：MAX_CONCURRENT_LLM_CALLS（orchestrator/auditor）+ MAX_CONCURRENT_RETRIEVAL_CALLS（retriever）|
| retriever.py Semaphore | 納入 P2 範圍（原 proposal 遺漏）|
| _build_legal_reference | 放在 auditor.py（非 llm_utils.py），private helper |
| Test import regression | test_retriever_phase3.py 需同步更新 import（app.constants）|
| 測試計畫 | 新增 test_llm_utils.py，12 tests（helper + call-site None guards）|

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|--------|---------|-----|------|--------|----------|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | — | — |
| Codex Review | `/codex review` | Independent 2nd opinion | 0 | — | — |
| Eng Review | `/plan-eng-review` | Architecture & tests (required) | 1 | CLEAR (PLAN) | 6 issues, 1 critical gap |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | — | — |
| DX Review | `/plan-devex-review` | Developer experience gaps | 0 | — | — |

**OUTSIDE VOICE (Claude subagent):** 6 findings — test import break (critical), semaphore resource conflation, content scope in synthesizer, None guard coverage gap, _build_legal_reference loop structure, unused Literal import.

**CROSS-MODEL:** Outside voice and eng review agreed on all 6 findings. No tension.

**UNRESOLVED:** 0 unresolved decisions.

**VERDICT:** ENG CLEARED — all 10 review decisions resolved. P1+P2 ready to implement. P0 tracked in TODOS.md.
