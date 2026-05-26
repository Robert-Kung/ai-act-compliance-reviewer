# TODO — `frontend-phase1` 後續 + 已知問題

> 本檔記錄 `frontend-phase1` archive 前後浮現、尚未處理的事項。
> 規劃排程時請以 OpenSpec proposal 為準，本檔僅作為 backlog 索引。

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

## 5. Phase 2 預留範圍（不在 phase 1 範圍）

- KB global exploration（Qdrant collection stats / Neo4j 圖譜瀏覽 / 測試 retrieval）
- Job 歷史列表 `GET /api/v1/jobs` + 對應 `/jobs` UI
- 介面風格統一 design system 決策（含 shadcn/ui 評估）
- Server-side PDF rendering
- Admin auth gate
- Prompt 編輯 UI
