# TODO — `frontend-phase1` 後續 + 已知問題

> 本檔記錄 `frontend-phase1` archive 前後浮現、尚未處理的事項。
> 規劃排程時請以 OpenSpec proposal 為準，本檔僅作為 backlog 索引。

---

## 1. 需另開 OpenSpec proposal 的大事

### 1.1 RAG + KB ingestion 架構整修
2026-05-25 跑 `frontend-phase1` 11.4 真實 e2e 時暴露的多層 bug，影響 Retriever 對高風險 feature 的覆蓋判定。

| # | Bug | 影響 | 來源 |
|---|---|---|---|
| 1 | `required_articles.json` 列了 `annex-iii-1` ~ `annex-iii-8`，但 KB 完全沒有這些 id | **block pipeline** — 高風險 feature 三次 retry 後 hard-fail | [required_articles.json](backend/app/config/required_articles.json) |
| 2 | KB 實際 Annex id 是 `annex-III`（大寫羅馬、僅章層級）。case + granularity 雙重不符 | 同上 | [ingestion.py:370-391](backend/app/rag/ingestion.py#L370-L391) |
| 3 | 源 XHTML 的 Annex 子點（1. Biometrics / 2. Critical infrastructure / …）是純文字、無獨立 element id，ingestion 沒做 text-level 子點解析 | 失去最有用的細粒度 | [ingestion.py:370-391](backend/app/rag/ingestion.py#L370-L391) |
| 4 | Neo4j 寫入 title 時 em-dash (`—`) 變成 surrogate-escape `\udce2\udc80\udc94`；Qdrant 同欄位乾淨 | PDF / debug view 顯示亂碼 | `app/rag/graph_store.py`（待查 driver 編碼設定） |
| 5 | Concept node（如 `Human Oversight`）漏進 Qdrant，被當作 chunk 回傳 | retrieval 結果雜訊 | ingestion 篩選 / Qdrant payload 設計 |

**修法選項**（proposal 內細談）：
- A. 改 `required_articles.json` 對齊 chapter 級 → 5 min，最小 unblock，retrieval 拿 Annex III 整章
- B. ingestion 加 Annex 子點解析（regex 切「1. / 2. /…」）+ 新 id 規則 → 1-2hr，最完整
- C. retriever 容錯：required id 用 prefix/case-insensitive 比對 → 30 min，不動 KB
- D. Neo4j 驅動端 encoding 修復 + Concept filter → 與上面平行

建議 proposal 名稱：`rag-kb-alignment` 或 `rag-data-fidelity`。

---

### 1.2 Analyzer prompt 是否強制英文輸出？
**目前行為**：Analyzer prompt 純英文（[analyzer.md](backend/app/prompts/analyzer.md)），但未指定 output 語言，所以中文輸入會得到中文 feature name。

**影響**：
- Retriever query 1（`name + description`）會帶中文 → 跨語言 embedding 召回率較低
- Query 2/3 是純英文，受影響有限（`nomic-embed-text-v2-moe` 是多語模型，仍可用）

**選項**：
- A. Prompt 加 `Output name/description fields in English regardless of input language` → 統一 retrieval 語言
- B. 保留原語供前端顯示，另存英文翻譯欄位給 retrieval
- C. 不動，接受 cross-language 召回略損

需要產品決策。`name` 在前端 UI 顯示，改英文會影響中文使用者體驗。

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
