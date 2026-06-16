## 1. Backend — Report Model + Job Cache

- [x] 1.1 Add `language: Literal["en","zh-Hant"]`, `machine_translated: bool = False`, and `source_language: Optional[str]` to `GapReport` in `backend/app/models/report.py`
- [x] 1.2 Add `report_translations: dict[str, GapReport]` (locale → translated copy) to `Job` in `backend/app/services/job_store.py`, plus a lock-guarded get/set on the store
- [x] 1.3 Confirm reports persisted/serialized without the new fields still deserialize (defaults applied)

## 2. Backend — Locale-Targeted Synthesis

- [x] 2.1 Parameterize `app/prompts/synthesizer.md` by target language (write all human-readable fields in that locale)
- [x] 2.2 Thread the target locale through `app/services/synthesizer.py` and the orchestrator/analyze entrypoint; set `GapReport.language` (also threaded through `app/services/auditor.py` + `micro_audit.md`/`topology_audit.md` — gap text is generated there, not in the synthesizer; confirmed with user)
- [x] 2.3 Default locale to `en` when the request omits it (back-compat)

## 3. Backend — Translator Service

- [x] 3.1 Create `app/services/translator.py`: `translate_report(report, target)` translating only `title`/`description`/`suggestion`/`executive_summary`; preserve `id`/`severity`/`tags`/`confidence`/`references`/`node_id`; never touch `references.text`
- [x] 3.2 Single LLM call over the whole report with a fixed legal-term glossary in the prompt; set `machine_translated=True`, `source_language=report.language` (parallel fan-out + alignment pass deferred until eval 5.5 shows term drift — see design Decision 4)
- [x] 3.3 Reuse `retry.py` + `llm_utils.py` for retries/JSON extraction; validate output against `GapReport` — on failure, return the original report + log `translation_failed` (no partial report)

## 4. Backend — Report API

- [x] 4.1 Add `?lang=<locale>` to `GET /reports/{job_id}` in `app/routers/reports.py`; validate the value (invalid → 422 or default to report language)
- [x] 4.2 Route logic: `target == report.language` → original; cache hit → cached copy; miss → translate + cache (per-(job,locale) lock to avoid double-translate)
- [x] 4.3 Preserve existing 202 (processing) and 500 (failed) behavior — regression guard

## 5. Backend — Tests + Evals

- [x] 5.1 Unit: translator preserves structural fields, never touches `references.text`, sets MT flags
- [x] 5.2 Unit: report route — original passthrough, cache hit, cache miss→translate, invalid lang, still-processing 202 (regression)
- [x] 5.3 Unit: translation-failure path returns the original report, logs, no partial
- [x] 5.4 Eval: zh-vs-en synthesizer output on the same document — baseline gap count/quality, flag silent zh degradation (`tests/evals/test_i18n_evals.py`, RUN_EVALS-gated)
- [x] 5.5 Eval: translator output preserves severity/ids and uses consistent legal terms across gaps (`tests/evals/test_i18n_evals.py`, RUN_EVALS-gated)

## 6. Frontend — react-i18next Setup

- [x] 6.1 Add `i18next` + `react-i18next` deps; create `src/i18n/` with config (`fallbackLng: 'en'`, detection order localStorage → navigator) and `en` / `zh-Hant` resource bundles (lazy-loaded / code-split so the inactive locale isn't shipped eagerly)
- [x] 6.2 Wrap the app in `src/main.tsx`; sync `document.documentElement.lang` on locale change; persist explicit choice to `localStorage`; read localStorage synchronously to avoid first-paint flash
- [x] 6.3 Map `navigator.language` `zh*` → `zh-Hant`, else `en`, for first-visit default
- [x] 6.4 Add a self-hosted, subset Noto Sans TC `@font-face` (`font-display: swap`, weights {400,600,700}) and set `--font-sans: "Helvetica Neue", Helvetica, Arial, "Noto Sans TC", sans-serif` in `src/index.css` (Latin stays Helvetica, Han falls through to Noto); keep the serif-italic wordmark English; audit/relax `leading-tight`/`leading-snug` on gap titles, severity descriptions, and message log for Han density (design Decision 13) — subset covers UI-chrome glyphs (73 KB/weight); dynamic report Han falls through to OS CJK faces in the stack
- [x] 6.5 Use `Intl.DateTimeFormat` / `Intl.NumberFormat` keyed to the active locale for any rendered dates/numbers (e.g. `generated_at`, summary counts)

## 7. Frontend — Toggle + String Migration

- [x] 7.1 Add the language toggle to `src/components/Header.tsx` as a segmented `中 / EN` capsule (`rounded-[100px]`, active = `bg-accent text-white`) between Recent Jobs and System Online; `radiogroup`/`aria-pressed` + `focus-visible:ring-accent` + per-segment English `aria-label`; on narrow widths collapse System Online to its dot (design Decision 10) — extracted as `src/components/LanguageToggle.tsx`
- [x] 7.2 Migrate strings in `Header`, `UploadArea`, `SplitView`, `AgentTrail`, `PdfExportButton` to `t()` keys
- [x] 7.3 Migrate strings in `src/components/debug/*` and `src/routes/*` to `t()` keys (debug chrome/empty-states migrated; technical identifiers — status enums, selection-reason chips, scores, agent wsNames — kept English per design "agent trace stays native")
- [x] 7.4 Author `zh-Hant` resources for all keys

## 8. Frontend — Locale-Aware Report Flow

- [x] 8.1 Send the active locale with the analyze/upload request (`src/components/UploadArea.tsx` / submit path)
- [x] 8.2 Fetch the report with `?lang=<activeLocale>` — implemented in `src/routes/HomeRoute.tsx`. REVISED (design Decision 12b, post-test): the UI toggle no longer auto-fetches; report translation is an explicit Translate button (`SplitView`), which issues the `?lang=` fetch and shows a loading/disabled state. Initial load fetches the original report (no `?lang=`).
- [x] 8.3 Show a machine-translation disclaimer banner when the returned report's `machine_translated` is true: info-level (`bg-accent/10 text-accent border-line` + `Info` icon, never red/amber), as the first child inside the report panel scroll area (inline, not sticky/page-top), written in the viewing language only, with a "View original ↗" action wired to `source_language`, non-dismissible (design Decision 12)
- [x] 8.4 Only fetch/re-fetch the report once the job is DONE (mid-stream toggle just changes chrome; report fetch waits for completion — preserves existing 202 behavior)

## 8b. Frontend — Jobs List (mixed languages)

- [x] 8b.1 In `src/routes/JobListRoute.tsx`, render each row in its own `report.language` with a neutral language badge (`bg-bg text-muted border-line rounded-full text-[10px]`, the gap-tag style — never the severity palette, no new column) inline in the filename cell; do NOT translate the list on render; show the badge only when the row language differs from the active UI locale (design Decision 11) — required `language` added to `JobSummary` model + `/jobs` endpoint
- [x] 8b.2 Translation is triggered only when a report is opened in a non-matching locale (the `?lang=` fetch when viewing the report)

## 9. Frontend — Tests

- [x] 9.1 Unit: locale resolution (localStorage wins → navigator `zh*`→`zh-Hant` → `en` default) and `<html lang>` sync (`tests/unit/i18n.test.ts`, 6 tests pass)
- [x] 9.2 e2e: toggle switches chrome, re-fetches the report in the new locale, shows the MT disclaimer, and the choice persists across reload (`tests/e2e/i18n-toggle.spec.ts`, self-contained via route interception). NOTE: authored but not executed in this session — the frontend dev server can't boot here (tsx/Node-18 startup bug + ports 3000–3005 occupied by other apps); runs in the normal docker e2e env (frontend on :3079).

## 10. Verification

- [x] 10.1 `npm run lint` + `npm test` pass; backend test suite + new evals pass — `npm test` 51/51 pass; backend 284 pass + 2 evals skipped (RUN_EVALS-gated). Two PRE-EXISTING failures remain (confirmed at HEAD, unrelated to i18n): `npm run lint` reports `vitest.config.ts` (vite version mismatch) + `RetrievalView` custom-component `key` type quirk; pytest `test_config::test_defaults` (`.env` model-default drift). No new lint/test failures introduced by this change.
- [~] 10.2 Manual: submit in zh → native zh report (no disclaimer); toggle to en → translated copy with disclaimer; toggle back → original, no re-translate (cache hit) — NOT executed in this session (requires the full running stack + live LLM; the frontend dev server can't boot here and no provider is reachable). Covered structurally by the `?lang=` route tests (cache hit/miss) + the e2e spec.
