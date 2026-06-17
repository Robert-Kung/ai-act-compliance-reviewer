## Context

The frontend (React 19, react-router-dom v7, Vite, Tailwind v4) renders all UI text as
hardcoded English literals across `Header`, `UploadArea`, `SplitView`, `AgentTrail`, the
debug views, and the three routes. There is no i18n library or locale state today.

The compliance report is produced by the **synthesizer** agent
(`backend/app/services/synthesizer.py` + `app/prompts/synthesizer.md`) and stored as a
`GapReport` (`app/models/report.py`) on an **in-memory** job (`app/services/job_store.py:56` —
*"In production, this would be backed by PostgreSQL. For now... MVP"*, with LRU eviction at 100
jobs). `GET /api/reports/{job_id}` returns it verbatim. Reports do not survive a server restart.

Product decision (D1/D2 in eng review): localize both UI chrome and report content; default from
browser language; persist explicit choice; use react-i18next; and **generate the report in the
locale active at submission time**, translating to the other language only on demand.

## Goals / Non-Goals

**Goals:**
- One global language toggle (`zh-Hant` ⇄ `en`) on every route, via react-i18next.
- First-visit default from `navigator.language`; explicit choice persisted to `localStorage`.
- Report generated once in the submission-time locale (single language, no MT on the primary view).
- Switching language after a report exists translates on demand and caches the copy.
- Translated copies clearly marked machine-translated; quality protected by evals.

**Non-Goals:**
- Languages beyond Traditional Chinese and English.
- DB persistence of jobs/reports or cross-restart translation cache (separate proposal).
- Translating EU AI Act legal-reference excerpts (`LegalReference.text`) — quoted source text.
- URL-encoded locale routes (`/zh/...`) — locale is app state, not routing.
- Bilingual nested fields on every report field (rejected — see Decision 2).

## Decisions

### 1. react-i18next for the frontend layer
Use `i18next` + `react-i18next` with two resource bundles (`en`, `zh-Hant`) and a
`languageDetector` (localStorage → navigator). Rationale (D2): it's the Layer-1 standard;
interpolation, fallback, namespaces, and `<html lang>` sync are solved and tested. A hand-rolled
dict was considered and rejected — it re-implements i18next's fallback/interpolation poorly the
moment requirements grow.

### 2. Report generated in submission-time locale; single-language `GapReport`
The analyze request carries the active locale. The synthesizer prompt is parameterized by target
language and writes the gap analysis directly in it. `GapReport` carries one `language` field, not
per-field `{en, zh_hant}` objects. Rationale (D1 + Arch finding 1): the job store is in-memory and
ephemeral, so there is no cross-restart persisted report to make permanently bilingual; baking
bilingual fields into every field is dead schema weight plus frontend `pick()` machinery. One enum
field is the whole schema change. The `schema-updates` capability from the first draft is dropped.

### 3. On-demand translation, cached on the in-memory job
A new `app/services/translator.py` translates a finished `GapReport` to a target locale.

```
GET /reports/{job_id}?lang=<target>
        │
        ├─ target == report.language ?  ──► return job.report (no LLM)
        │
        └─ else ► job.report_translations[target] cached?
                    ├─ hit  ──► return cached copy (no LLM)
                    └─ miss ──► translator.translate_report(job.report, target)
                                  → cache on job, return
```

`Job` gains `report_translations: dict[str, GapReport]` next to the existing `report`
(`job_store.py:49`). Evicted/restart → re-translate (acceptable; it is a cache). Rationale: only
pay translation cost when someone actually switches; keeps the synthesizer focused on legal
reasoning (SoC); mirrors how `report` already lives on the job.

### 4. Translator call shape: single call with glossary; alignment pass only if eval proves drift
Translate the whole `GapReport` in one LLM call with a fixed legal-term glossary
(e.g. high-risk→高風險, conformity assessment→符合性評估) in the prompt. One call over the full
report gives cross-gap terminology consistency for free — the glossary plus shared context already
constrain drift. Rationale (D1b + outside-voice OV2): a parallel-per-gap + cross-gap-alignment-pass
design was considered and rejected as unverified over-engineering. The translator-quality eval
(5.5) measures term drift directly; only if it shows real drift do we add a parallel fan-out +
alignment pass. Start simple, let the eval decide.

```
report (all gaps) ──1 LLM call (glossary in prompt)──► translated GapReport (machine_translated=true)
                                  │
                                  ▼  if eval 5.5 shows term drift:
                          add parallel fan-out (semaphore N) + alignment pass
```

### 5. Machine-translation marking + evals
Translated copies set `machine_translated=true` and `source_language=<original>`. The UI shows a
"machine translation, refer to the original" banner on the non-original language. Two evals guard
quality: (a) zh-vs-en synthesizer output on the same document (catch silent zh analysis
degradation — Code-quality finding 3); (b) translator output preserves severity/ids and uses
consistent legal terms. Rationale: this is a compliance tool; mistranslated legal text read as
authoritative is the worst failure mode.

### 6. Concurrency guard on translation
A per-(job, locale) lock prevents two simultaneous `?lang=` misses from double-translating (double
LLM spend). Reuse the `JobStore._lock` pattern. P3 — correctness-preserving, cost optimization.

### 7. Jobs-list shows original language + badge; translate only on open (OV1)
`/jobs` lists reports of mixed generation languages. The list does NOT translate rows — each row
renders its own `report.language` and carries a small language badge. Translation is triggered
only when a report is opened in a non-matching locale. Rationale: a single global toggle over a
mixed-language list must not fire N translation calls on render. The list shows metadata
(filename, time, summary counts) which is locale-neutral; only the badge reflects per-row language.

### 8. CJK webfont self-hosted and subset (OV3)
The screen UI currently relies on `var(--font-sans)` with no CJK `@font-face`; only `print.css`
names `Noto Sans CJK TC`, assuming an OS install. Add a self-hosted, subset **Noto Sans TC**
`@font-face` to the `--font-sans` stack with `font-display: swap`. Rationale: a non-CJK OS (some
Linux, CI screenshot runners) renders tofu otherwise; subsetting keeps the multi-MB font in check.

### 9. i18next resource loading and formatting
Resource bundles are code-split / lazy-loaded so the inactive locale isn't shipped eagerly.
Date/number rendering uses `Intl` (`Intl.DateTimeFormat`/`NumberFormat`) keyed to the active
locale, not hardcoded formatting. The languageDetector reads `localStorage` synchronously to avoid
a first-paint flash before the persisted choice applies.

### 10. Header toggle: segmented `中 / EN` pill (plan-design-review)
A two-segment capsule (`rounded-[100px]`, matching the System Online pill) with the active
segment filled `bg-accent text-white` and the inactive `text-muted hover:text-ink`. Placed between
the Recent Jobs link and the System Online pill. Labels in their own script (`中`, `EN`) — no flags
(flags denote countries, not languages). Implemented as a `radiogroup`/`aria-pressed` control with
the existing `focus-visible:ring-accent` token and an English `aria-label` per segment
("Switch to Traditional Chinese"). On narrow widths the System Online pill collapses to its dot and
the toggle stays (language is a primary control; status is ambient).

### 11. Jobs-list language badge: neutral tag, never severity palette (plan-design-review)
The badge uses the neutral tag style already used for gap tags (`bg-bg text-muted border border-line`,
`rounded-full text-[10px]`), placed inline in the filename cell — NOT a new column and NOT any
saturated/severity color (which would falsely read as status or risk). Shown only when the row's
generation language differs from the active UI locale, so it reads as "this one needs translation
if opened" rather than per-row noise.

### 12b. Report translation is an explicit manual action, not auto-on-toggle (post-test revision)
**Supersedes the auto-on-toggle part of Decisions 3/12.** User testing showed auto-translating on
every UI-language switch is the wrong default: report translation is a slow single LLM call over
all gaps, so a toggle blanked the report with no affordance, and rapid toggling fired redundant
calls. The cheap UI-language toggle (`中/EN`) now only switches chrome instantly and never
re-fetches the report. When the active locale differs from the report's generation locale, the
report panel shows an explicit **Translate** button (info-level banner); translation fires only on
click. The button carries the in-flight loading/disabled state (frontend rapid-click guard), backed
by the existing per-(job,locale) lock (Decision 6). The MT disclaimer's "View original" re-fetches
the native report without changing the UI language. Rationale: decouples free chrome i18n from
expensive report MT; nothing is translated without an explicit, auditable user action — safer for a
compliance tool.

### 12. MT disclaimer banner: info-level, inline-top, target-language only (plan-design-review)
Info-level treatment (`bg-accent/10 text-accent border border-line` + `Info` icon) — never red/amber
(which reads as error and alarms a compliance officer). Rendered as the first child inside the report
panel's scroll area (inline, scrolls away; not sticky, not page-top — the right-hand legal source
panel is untranslated and must not be implicated). Written in the viewing language only (not bilingual
stacked), with a "View original ↗" action wired to `source_language`. Non-dismissible (it is a
liability disclaimer); it scrolls away naturally.

### 13. CJK type: Latin stays Helvetica, Han uses subset Noto Sans TC (plan-design-review)
Refines Decision 8. Font stack appends CJK after Latin so Latin glyphs keep Helvetica and only Han
falls through: `--font-sans: "Helvetica Neue", Helvetica, Arial, "Noto Sans TC", sans-serif`. The
subset MUST include weights {400, 600, 700} (the UI relies on `font-semibold`/`font-bold`; missing
weights → faux-bold Han). The serif-italic wordmark "AI Act Guardian" stays English in both locales
(CJK has no true italic). Audit tight leading (`leading-tight`/`leading-snug` on gap titles, severity
descriptions, message log) and relax it for denser Han text.

## Risks / Trade-offs

- **zh-generated analysis quality < en** (synthesizer reasons over English law, writes Chinese) →
  eval (5a) measures it; if zh degrades materially, fall back to analyze-in-en + translate for zh.
- **Translator emits malformed JSON / drops a gap** → validate against the `GapReport` pydantic
  model (reuse synthesizer parsing); on failure, log and return the original with a translation-failed
  flag rather than a partial report.
- **Unbounded fan-out hits LLM rate limits** → `asyncio.Semaphore` bound (Decision 4).
- **Cache lost on eviction/restart** → re-translate on next request; acceptable for a cache.
- **Untranslated key leaks to UI** → react-i18next `fallbackLng: 'en'` returns English, never the key.

## Migration Plan

1. Backend: add `language`/`machine_translated`/`source_language` to `GapReport`, locale param on
   synthesizer, `translator.py`, `Job.report_translations`, `?lang=` on the report route.
2. Frontend: add react-i18next + resources + toggle; send locale on analyze; fetch report with
   `?lang=` and re-fetch on toggle; MT banner.
3. Rollback: revert frontend (English-only UI, no `?lang=`) and/or the synthesizer locale param.
   The additive `GapReport` fields are optional and can stay.

## Open Questions

- Should the debug view's agent reasoning trace also follow the toggle, or only the final report?
  (Current design: only the final report; the agent trace stays in its native language.)
