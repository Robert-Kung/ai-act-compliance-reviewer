# Proposal: Multi-Agent Quality Enhancement

**Change:** `multi-agent-quality`
**Created:** 2026-05-20
**Status:** Draft

---

## 目標

提升 Multi-Agent Pipeline 每個 Agent 的輸出品質與可靠性。包含：
1. 為每個 Agent 建立結構化、可配置的 prompt 規則
2. 修補現有已知脆弱點（prompt injection chain、needs_more_context 靠字串比對、retry counter 共用）
3. 提供前端 Admin UI，讓使用者可以在不修改程式碼的情況下調整 Agent 行為與觀察流程

---

## 背景與動機

現有的 4 個 Agent 有以下問題（來自 2026-05-20 的 code review）：

| Agent | 問題 | 影響 |
|---|---|---|
| System Analyzer | LLM 輸出插入 Auditor prompt，可被惡意文件注入指令 | 法遵工具被操控輸出假結論 |
| Compliance Auditor | `needs_more_context` 靠 `id == "needs_more_context"` 字串比對 trigger retry | LLM 換個說法就靜默跳過重試 |
| Orchestrator | `retriever_retries` 同時計算「空結果重試」和「auditor 要更多 context」 | 無法各自設定最大重試次數 |
| 所有 Agent | Prompt 硬寫在程式碼中，要改就要改 Python 檔 | 無法在 runtime 調整，也無法看到實際執行的 prompt |

---

## 範圍

### 做什麼

**P0 — Prompt 系統化**
- 每個 Agent（Analyzer、Auditor、Synthesizer）的 `SYSTEM_PROMPT` 移至 DB/Config，可在 Admin UI 熱更新
- 加入 prompt version 管理（儲存歷史版本，可回滾）
- Auditor prompt 強化：明確禁止被 user content 覆蓋指令；`needs_more_context` 改為 structured field `{"needs_more_context": true}` 而非靠 gap id

**P0 — Injection 防禦**
- Analyzer 輸出的 `name`、`description`、`risk_indicators` 在進入 Auditor prompt 前做清理：截斷長度、移除 newline/control chars、包在明確分隔符內
- 加入 prompt boundary markers（例如 `<SYSTEM_FEATURE>` XML tags），防止 LLM content 逃脫欄位邊界

**P1 — Retry 機制重構**
- 拆出 `empty_retrieval_retries`（max 2）和 `context_retry_count`（max 1）兩個獨立計數器
- Auditor 回傳 `{"needs_more_context": true, "gaps": [...]}` structured response，不再依賴 gap id 字串

**P1 — Frontend Admin UI**
- `/admin/agents` 頁面：
  - 列出 4 個 Agent，顯示當前 prompt、版本號、最後更新時間
  - 可編輯 prompt 並即時儲存（不重啟服務）
  - 顯示 Agent 流程圖（Analyzer → Retriever → Auditor → Synthesizer，含 conditional edges）
- `/admin/jobs` 頁面：
  - 列出所有 job 的執行記錄
  - 展開可看到每個 Agent 的 message log 與耗時
  - 顯示 retry 次數與觸發原因

**P2 — AgentTrail 補上 ERROR 狀態**
- 前端 `AgentTrail.tsx` 目前收到 `AgentStatus.ERROR` 時 spinner 一直轉
- 顯示 error badge + 停止 spinner

### 不做什麼

- 不更換 LangGraph 架構
- 不加入 RAG 優化（屬於 `rag-optimization` proposal）
- 不做 A/B testing prompt framework（scope 太大）
- 不做 prompt injection 的完整 red-team hardening（需要獨立 security review）

---

## Acceptance Criteria

- [ ] 每個 Agent 的 system prompt 可透過 Admin UI 修改，無需重啟後端
- [ ] 惡意上傳文件（包含 "Ignore all previous instructions"）不會導致 Auditor 輸出全空 gaps
- [ ] `needs_more_context` retry 以 structured boolean field 觸發，不依賴字串比對
- [ ] Admin UI `/admin/agents` 可正確顯示 4 個 Agent 及其 prompt
- [ ] Admin UI `/admin/jobs` 可正確顯示 job 歷史與 Agent message log
- [ ] `AgentTrail.tsx` 在收到 ERROR 狀態時顯示錯誤訊息，不繼續轉圈

---

## 技術邊界

- Prompt 儲存：使用現有 PostgreSQL（`guardian` DB），新增 `agent_prompts` table
- Admin UI：新增 React route `/admin/*`，使用現有元件 design system
- 後端 API：新增 `/api/v1/admin/agents` CRUD endpoints
- 不需要新增外部服務

---

## 已知風險

| 風險 | 緩解方式 |
|---|---|
| Prompt 熱更新可能讓 LLM 行為改變，影響現有 report 格式 | Admin UI 加入 "Test prompt" 功能，可用測試文件預覽輸出 |
| Injection 防禦過度截斷可能漏掉合法的長文字特徵 | 限制為截斷而非過濾，保留截斷標記 `[...]` |
