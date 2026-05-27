## Context

The backend `JobStore` is an async-safe in-memory dict at [backend/app/services/job_store.py](backend/app/services/job_store.py) with LRU eviction at 100 DONE/FAILED jobs. Single-user side project; no auth; jobs are lost on server restart and that is currently acceptable.

The frontend has two routes today: `/` (HomeRoute, a three-stage state machine for upload→processing→results) and `/jobs/:job_id` (JobDebugRoute). There is no way to list jobs, and Home's "results" stage lives entirely in React local state — refreshing the page drops the report even when the backend still has it.

This change adds the missing index. A follow-up change will swap the in-memory store for SQLite without altering this design's public surface.

## Goals / Non-Goals

**Goals:**
- Single `GET /api/v1/jobs` endpoint returning a flat list of summary objects suitable for an index table.
- `/jobs` page that lets the user find any past job by filename, sort by creation time, and click through to either the existing results view (DONE) or the debug view (anything else).
- Reuse the existing results UI for "View Report" via a `?job_id=` query param on `HomeRoute`, so we do not maintain two report-rendering surfaces.
- Keep the door open for Phase 2 SQLite by treating `JobStore` as the only persistence seam.

**Non-Goals:**
- Persistence across server restarts (Phase 2).
- Delete, pagination, auto-refresh, SSE, per-user filtering, auth, email (all explicitly out).
- Any change to the orchestrator, agents, or report shape.

## Decisions

### D1. List endpoint returns a summary projection, not full `Job` objects

`GET /api/v1/jobs` returns `JobSummary[]`: `{ job_id, filename, status, created_at, completed_at, gap_count, error }`. The full `GapReport`, `messages`, and `ComplianceState` are never serialized into the list payload.

- **Why**: Reports can be large (full agent messages + state). Listing 100 of them in a single response is wasteful and slow on the JSON encode side. `gap_count` is the only report-derived field the table needs.
- **Alternative considered**: Return `Job` directly. Rejected — payload size and accidental exposure of internal state.

### D2. Sorting and search are client-side

Backend returns the unordered list (insertion order acceptable). Frontend handles sort toggle and filename substring search.

- **Why**: ≤100 rows. Server-side sort/filter adds query-param surface area and tests for negligible benefit. Phase 2's SQLite version can keep the same contract — if list size ever exceeds a few hundred, we revisit then.
- **Alternative considered**: Accept `?sort=` and `?q=` params. Rejected for Phase 1 as YAGNI.

### D3. `gap_count` is computed at response time, not stored

The router calls `len(job.report.gaps)` when serializing each `Job` to `JobSummary`. `None` for non-DONE jobs.

- **Why**: No storage change needed. `JobStore` stays unchanged in shape; this fits Phase 2 (SQLite) too — `gap_count` becomes a `SELECT json_array_length(report_json -> 'gaps')` or a denormalized column at migration time.

### D4. "View Report" routes through `HomeRoute` with `?job_id=`, not a new route

Clicking `[View Report]` on a DONE row navigates to `/?job_id=<id>`. `HomeRoute` reads the query param on mount, calls `GET /api/v1/reports/{id}`, and jumps to its existing `results` stage.

- **Why**: Reuses the polished results UI (PDF export, gap cards, etc.) without duplicating it under a new route. The existing `/jobs/:id` debug view is intentionally a different surface (raw agent traces, debug-only).
- **Alternative A considered**: Make `[View Report]` go to `/jobs/:id`. Rejected — debug view is not the results view; users would see raw traces instead of the polished report.
- **Alternative B considered**: New `/reports/:id` route hosting just the results card. Rejected — would duplicate logic with HomeRoute's results stage. Query-param entry on Home is cheaper.

### D5. New endpoint URL is `/api/v1/jobs` (collection), keeping `/api/v1/jobs/{id}` semantics

Standard REST. The existing single-job endpoint already uses this path; the bare collection is the obvious sibling.

### D6. Manual refresh only

A `[Refresh]` button on the page triggers a re-fetch. No polling, no SSE.

- **Why**: Goal is a historical browser, not a live dashboard. Live progress already lives on HomeRoute during upload and on `/jobs/:id` for deep inspection.

## Risks / Trade-offs

- **Risk**: HomeRoute already mounts in a default upload state; reading `?job_id=` introduces a third mount path (fresh / mid-upload-resume / external-link). Edge case: invalid/expired `job_id` in URL.
  - **Mitigation**: On 404 from `/api/v1/reports/{id}`, show an inline "Report not found (server may have restarted)" banner and fall back to the upload stage. Covered by a scenario in `frontend-routing` delta.
- **Risk**: `gap_count` semantics drift if `GapReport` schema changes (e.g., gaps moved into a nested structure).
  - **Mitigation**: Single computation site in the router; if the shape changes, one place to update. Unit test asserts gap_count matches `len(report.gaps)` for a DONE fixture.
- **Trade-off**: Jobs vanish on server restart. List page may be empty after a deploy. Explicitly accepted for Phase 1; Phase 2 fixes it. Document on the page itself? — out of scope, single-user knows.
- **Risk**: Phase 2 SQLite migration may want to add fields (e.g., `report_size_bytes`) to `JobSummary`. The shape is additive-friendly, but consumers must treat unknown fields as optional. Frontend types should use the response shape narrowly (only fields actually read).

## Migration Plan

No data migration needed (in-memory, no persisted state). Deploy order:
1. Ship backend changes (`JobStore.list_all`, `GET /api/v1/jobs`, `JobSummary` model). Endpoint is additive.
2. Ship frontend route + nav. Page becomes reachable.

Rollback: revert frontend; backend endpoint is harmless to leave in place (no consumers means no traffic).

## Open Questions

- None blocking. Phase 2 (SQLite) will be its own change proposal and addresses persistence + the migration knob.
