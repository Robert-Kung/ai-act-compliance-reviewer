## Why

Single-user admin currently has no way to retrieve a past compliance report once they lose the in-memory React state (refresh, tab close, navigation away). The backend keeps up to 100 jobs in memory and the `/jobs/:id` debug route exists, but there is no index — recovering an old report requires manually remembering the opaque `job_id`. This blocks the most basic workflow ("show me the report I generated yesterday") and makes demos painful.

## What Changes

- Add `JobStore.list_all()` method returning all in-memory jobs.
- Add `GET /api/v1/jobs` endpoint returning a list of `JobSummary` objects (`job_id`, `filename`, `status`, `created_at`, `completed_at`, `gap_count`, `error`).
- Add `/jobs` frontend route rendering a table of jobs with:
  - Columns: Created, Filename, Status, Gaps, Actions
  - Created column header toggles ascending/descending sort (default desc)
  - Filename search box (substring, case-insensitive, client-side filter)
  - Action buttons routed by status: DONE → `[View Report]` + `[Debug]`; FAILED → `[View Error]`; others → `[Debug]`
  - Manual refresh button (no auto-refresh)
- Modify `HomeRoute` to accept `?job_id=xxx` URL query: on mount, fetch `/api/v1/reports/{id}` and jump straight to the results stage. This makes `[View Report]` reuse the existing results UI rather than the debug view.
- Add `Recent Jobs` link to the header nav.

**Non-goals (Phase 1):** persistence (SQLite is Phase 2), delete endpoint, pagination, auto-refresh / SSE, per-user filtering, auth, email delivery.

## Capabilities

### New Capabilities
- `jobs-list`: List all jobs known to the in-memory `JobStore`, exposing a summary projection (filename, status, timestamps, gap count) for index pages and admin tooling.

### Modified Capabilities
- `frontend-routing`: Adds the `/jobs` route, the `Recent Jobs` header nav entry, and `?job_id=` deep-link support on `HomeRoute` for jumping into the existing results stage.

## Impact

- **Backend code**: `backend/app/services/job_store.py` (new `list_all`), `backend/app/routers/` (new `GET /api/v1/jobs`), `backend/app/models/` (new `JobSummary` schema).
- **Frontend code**: `frontend/src/routes/` (new `JobListRoute`, modified `HomeRoute` for query-param hydration), `frontend/src/components/` (header nav), router config.
- **APIs**: New `GET /api/v1/jobs`. No breaking changes; existing endpoints untouched.
- **Tests**: Unit tests for `JobStore.list_all` and the new router; frontend component tests for `JobListRoute` and `HomeRoute` query-param behavior.
- **Operational**: Jobs still vanish on server restart — explicitly accepted for Phase 1; persistence is Phase 2.
- **Out of scope (future)**: `SqliteJobStore` behind the same interface and a `JOB_STORE_BACKEND` env flag will land in a follow-up change.
