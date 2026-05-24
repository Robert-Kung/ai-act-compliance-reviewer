# TODO — `frontend-phase1` 後續 + 已知問題

> 本檔記錄 `frontend-phase1` archive 前後浮現、尚未處理的事項。
> 規劃排程時請以 OpenSpec proposal 為準，本檔僅作為 backlog 索引。

---

## 1. 進行中的 proposal

### 1.1 `rag-data-and-graph-alignment`（已起草）
2026-05-25 起草。涵蓋 11.4 真實 e2e 暴露的 5 條 bug + retriever metadata-first 重構 + analyzer 強制英文輸出。
- Proposal: [openspec/changes/rag-data-and-graph-alignment/proposal.md](openspec/changes/rag-data-and-graph-alignment/proposal.md)
- Design: [openspec/changes/rag-data-and-graph-alignment/design.md](openspec/changes/rag-data-and-graph-alignment/design.md)
- Tasks: [openspec/changes/rag-data-and-graph-alignment/tasks.md](openspec/changes/rag-data-and-graph-alignment/tasks.md)
- Spec deltas: retriever-agent / analyzer-agent / auditor-agent / document-intake / legal-knowledge-metadata

執行順序：Lane A（資料保真）+ Lane B（metadata 預處理）平行 → Lane C（retriever 重構）→ Lane D（agent / pipeline 對齊）。

---

## 2. `frontend-phase1` spec 內未驗收項

### 2.1 Task 6.7 — PDF 手動跨瀏覽器測試
- Playwright 只覆蓋 Chromium
- 未驗證 Firefox / Safari 的 `@media print` + CJK 字型行為
- 建議：列入 manual QA checklist，下次 release candidate 時跑

### 2.2 Task 11.4 — 真實文件 end-to-end（**部分驗證**）
2026-05-25 部分跑通：
- ✅ LLM / embedding server 可達
- ✅ KB ingest 成功（Qdrant 756 points + Neo4j 779 nodes / 1518 edges）
- ✅ Upload + Analyzer 正常產生 features（用 `httpx`，不要用 Git-Bash 的 `curl`）
- ❌ Retriever 對高風險 feature hard-fail（被 1.1 第 1、2 條 block）
- ❌ 因此無法驗證「完成後 `/jobs/{id}` 顯示 4 agent + retrieval + messages」
- ❌ 無法驗證「進行中 `/jobs/{id}` 即時更新」
- ❌ 無法驗證「結果頁匯出 PDF 中文渲染正常」

**前置依賴**：1.1 修完後重跑。
**Fixture**：[tests/fixtures/e2e-test-spec.md](tests/fixtures/e2e-test-spec.md)（中文金融 AI 系統規格，可重複使用）。

---

## 3. Review 階段刻意保留現狀的事

| 項目 | 決議 | 原因 |
|---|---|---|
| `messageKey` 同毫秒 collision 時會 dedupe | 保留現狀 | 後端 ms 精度 timestamp，同 ms 同內容近乎必然真重複 |
| useJobDebug.test 的 `act()` warning | 不修 | 測試全綠，warning 來自 `vi.waitFor` 內 state update，社群 pattern 工程量大 |

---

## 4. 順帶發現、未處理的潛在改進

| 位置 | 問題 | 嚴重度 |
|---|---|---|
| [documents.py:109](backend/app/routers/documents.py#L109) | `task.add_done_callback(lambda t: t.exception() and logger.error(...))` — task 未完成時 `.exception()` 會 raise `InvalidStateError` | 低，pre-existing |
| [HomeRoute.tsx:21-37](src/routes/HomeRoute.tsx#L21-L37) | report polling 20×3s 後靜默放棄、UI 無提示 | 中，UX bug |
| [debug.py](backend/app/models/debug.py) `JobDebugSnapshot.messages` | 長跑 job 無分頁，理論上可無限增長 | 低，MVP 可接受 |

---

## 5. Pre-existing 已知狀態

- [test_config.py](backend/tests/unit/test_config.py)`::TestSettings::test_defaults` 失敗 — 環境變數 drift，非本期 scope。CI 跑測試時用 `--deselect` 排除。
- Git-Bash `curl -F "file=@..."` 上傳 markdown 會把 UTF-8 中文 byte 變 surrogate-escape；用 `httpx` / 前端 `fetch` 都沒事。**測試文件時用 Python 上傳**。

---

## 6. Phase 2 預留範圍（不在 phase 1 範圍）

- KB global exploration（Qdrant collection stats / Neo4j 圖譜瀏覽 / 測試 retrieval）
- Job 歷史列表 `GET /api/v1/jobs` + 對應 `/jobs` UI
- 介面風格統一 design system 決策（含 shadcn/ui 評估）
- Server-side PDF rendering
- Admin auth gate
- Prompt 編輯 UI
