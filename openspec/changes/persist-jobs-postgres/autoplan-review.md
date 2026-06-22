# /autoplan Review Report — persist-jobs-postgres

Branch: master | Voices: Claude subagent only (codex binary missing → `[subagent-only]`)
Phases run: CEO (Phase 1), Eng (Phase 3). Design + DX skipped (no UI scope; no new developer-facing surface).

## Outcome: REVISE (re-spec required before implementation)

Two independent reviewers (blind to each other) converged on the same blocking defect: the
proposal/design/tasks were written against a **fictional JobStore interface**. Verified against
the real code.

## CEO consensus table (single voice — codex N/A)

| Dimension | Claude subagent | Consensus |
|---|---|---|
| 1. Premises valid? | NO — 4 shaky unstated premises | flagged |
| 2. Right problem? | PARTIAL — report-durability is the real need, not job-table | flagged |
| 3. Scope calibration | WRONG — both too big (persist `state`) and too small (no export/delete/re-run) | flagged |
| 4. Alternatives explored? | NO — SQLite, LangGraph checkpointer, in-memory+snapshot not weighed | flagged |
| 5. Competitive risk | retention-deletes-artifacts is a compliance-market liability | flagged |
| 6. 6-month trajectory | regret: persisted-but-not-exportable + silently-zeroed old reports | flagged |

## Eng consensus table (single voice — codex N/A)

| Dimension | Claude subagent | Consensus |
|---|---|---|
| 1. Architecture sound? | NO — JSONB `state` per-step write-amplification (document_text up to 10MB) | flagged |
| 2. Test coverage | NO — test DB dialect broken (JSONB on SQLite; aiosqlite not installed) | flagged |
| 3. Performance | merge_state rewrites multi-MB row 4-6×/job | flagged |
| 4. Security | minor (DSN handling) | ok |
| 5. Error paths | degrade-to-empty silently zeroes compliance findings | flagged |
| 6. Deployment risk | migration ordering vs app boot unspecified; DB-down at boot unhandled | flagged |

## Cross-phase themes (flagged independently by BOTH voices — high confidence)

- **T1 — Fictional interface + ignored pub/sub (CRITICAL).** Plan targets 6 non-existent methods;
  omits `subscribe`/`unsubscribe`/`add_message` fan-out (`_queues`) entirely. Verified: routers call
  the real 13 methods; agents.py depends on the in-process queue pub/sub.
- **T2 — Persisting fat `state` per-step is the real cost, not `messages`.** `merge_state` fires per
  node; `state` carries `document_text` (≤10MB). Since the design explicitly does NOT resume from
  state, it should not be written per-step at all.
- **T3 — Silent degrade-to-empty destroys compliance results.** A report failing pydantic reload
  surfaces as `gap_count=0`/DONE — a completed analysis rendered as "no findings." Worse than a 500
  in a compliance tool.
- **T4 — Retention deletes compliance artifacts.** LRU-by-another-name silently deletes old analyses;
  bound the blobs, never the report+metadata.
- **T5 — `state`'s fate under-evaluated.** Either adopt LangGraph Postgres checkpointer (and get
  resume) or don't persist `state`. Persist-but-can't-resume is incoherent.
- **T6 — Test/DB dialect + lighter alternatives.** SQLite + in-memory+snapshot were never weighed;
  test infra (JSONB on SQLite) is broken as-is.

## Verified blocking findings

- **F1 (critical):** Real methods: create_job, get_job, list_all, update_status, set_report,
  set_error, add_message, set_state, merge_state, subscribe, unsubscribe, get_translation,
  set_translation. Plan named create/get/list/set_status/fail/update_state — none exist.
- **F2 (critical):** `get_job` returns a **live mutable reference**; `list_all` returns shallow
  `replace()` copies. DB hydration returns detached snapshots → contract change must be documented +
  tested.
- **F3 (critical):** `_queues` pub/sub must stay in-process; `add_message` becomes persist-then-fanout;
  queues never persist. tasks 2.6 "remove the in-memory dict" must not delete `_queues`.
- **F10 (critical):** Test DB dialect: JSONB is Postgres-only; `sqlite+aiosqlite` DSN in conftest;
  `aiosqlite` not installed. Pick `JSON().with_variant(JSONB)` OR a Postgres testcontainer.

## Fix-in-design (before build)
- F4 (don't persist `state` per-step; strip `document_text` from any persisted blob)
- F6 (`model_dump(mode="json")`; explicit ComplianceState (de)serializer; tz/enum round-trip test)
- F9 (no silent degrade-to-empty; preserve raw + mark unreadable + log loudly)

## Fix-during-build
- F5 (retention NULL/active guard — active jobs immune)
- F7 (DB-down-at-boot handling in lifespan)
- F8 (`async_sessionmaker`; alembic upgrade head gates app boot via compose)
- F11 (single shared engine; lazy init so tests can override DSN)

## Decision Audit Trail

| # | Phase | Decision | Classification | Principle | Rationale |
|---|-------|----------|----------------|-----------|-----------|
| 1 | CEO | Skip Design phase | Mechanical | P3 | No UI scope (0 matches) |
| 2 | CEO | Skip DX phase | Mechanical (judgment) | P3 | No new developer-facing surface; matches incidental |
| 3 | CEO | Reframe to report-first durability | Taste | P1 | Report is the valuable artifact; state/messages are best-effort → premise gate |
| 4 | CEO | Drop LRU retention for compliance artifacts | Taste | P1 | Silent deletion of audits is a trust/market liability |
| 5 | Eng | Don't persist `state` per-step | Taste | P5+P3 | No resume path → per-step durability is pure cost |
| 6 | Eng | Fix fictional interface (re-spec D3 + tasks 2.3-2.5) | Mechanical | P5 | Factual defect; one right answer |
| 7 | Eng | Keep `_queues` pub/sub in-process | Mechanical | P5 | Queues are inherently per-process |
| 8 | Eng | No silent degrade-to-empty | Mechanical | P1 | Compliance tool must never zero findings silently |
| 9 | Eng | Pick test-DB strategy (variant vs testcontainer) | Taste | P1 | Both viable; fidelity vs speed |
