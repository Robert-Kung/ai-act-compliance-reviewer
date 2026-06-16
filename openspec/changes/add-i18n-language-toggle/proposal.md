## Why

AI Act Guardian currently ships an English-only interface, while its primary users
(Taiwan / CHT compliance and engineering teams) work in Traditional Chinese. Both the
UI chrome and the LLM-generated compliance report are locked to English, forcing users
to mentally translate legal-risk findings — exactly the content where precision matters
most. Adding a Traditional Chinese ⇄ English language toggle removes that friction and
makes the tool usable for non-English-fluent reviewers.

## What Changes

- Add a **language toggle** control in the header (`zh-Hant` ⇄ `en`) available on every route,
  built on **react-i18next** (the Layer-1 standard) rather than a hand-rolled layer.
- **Default language** resolved from `navigator.language` on first visit (`zh*` → `zh-Hant`,
  otherwise `en`); the user's explicit choice is then persisted to `localStorage` and wins on
  subsequent visits. The active locale also drives `<html lang>`.
- Migrate all hardcoded UI strings (Header, UploadArea, SplitView, AgentTrail, debug views,
  routes) to translation keys with `en` and `zh-Hant` resources.
- The report is generated **once, in the locale active at submission time** — the analyze
  request carries the locale, and the synthesizer writes the gap analysis directly in that
  language. `GapReport` gains a single `language` field. No per-field bilingual nesting.
- When a user switches language *after* a report exists, the report is **translated on demand**
  by a new translator service and the translated copy is **cached on the in-memory job**.
  `GET /reports/{job_id}?lang=<locale>` returns the original when the locale matches, the cached
  copy on a hit, and triggers translation on a miss.
- The translated copy is marked `machine_translated` with its `source_language`; the UI shows a
  "machine translation, refer to the original" disclaimer on the non-original language. Legal
  reference excerpts (`references.text`) are never translated.

## Capabilities

### New Capabilities
- `i18n-language-toggle`: Frontend localization — react-i18next setup, language context, persistence,
  browser-language default, the header toggle, `<html lang>`, sending the locale with the analyze
  request, and re-fetching the report per locale (with the machine-translation disclaimer).

### Modified Capabilities
- `synthesizer-agent`: Generates the report in a caller-supplied locale (single language); adds an
  on-demand translator that produces and caches a translated copy of a finished report.

## Impact

- **Frontend** (`src/`): add `react-i18next` + `i18next` deps; new `src/i18n/` (config + `en`/`zh-Hant`
  resources); header toggle; string migration across components/routes; analyze request sends locale;
  report fetch uses `?lang=` and re-fetches on toggle; MT disclaimer banner.
- **Backend** (`backend/app/`): `app/prompts/synthesizer.md` parameterized by target language;
  `app/services/synthesizer.py` accepts locale; new `app/services/translator.py` (reuses `retry.py`,
  `llm_utils.py`); `app/models/report.py` adds `language`, `machine_translated`, `source_language`;
  `app/services/job_store.py` adds `Job.report_translations` cache; `app/routers/reports.py` adds the
  `?lang=` query param and translate-on-miss path.
- **Persistence**: job store is in-memory (`job_store.py:56`); translated copies are cached only for the
  job's in-memory lifetime and re-translated after eviction/restart. No DB persistence (out of scope).
- **Evals**: a zh-vs-en synthesizer quality eval (catch silent zh analysis degradation) and a translator
  quality eval (legal term consistency, severity preserved). These touch LLM prompts — eval-gated.
- **Dependencies**: adds `react-i18next` + `i18next` (frontend). No new backend libraries.
