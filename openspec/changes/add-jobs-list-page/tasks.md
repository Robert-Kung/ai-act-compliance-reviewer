## 1. Backend — JobStore

- [x] 1.1 Add `async def list_all(self) -> list[Job]` to `JobStore` in `backend/app/services/job_store.py`. Acquire `self._lock`, return `list(self._jobs.values())`.
- [x] 1.2 Add unit test `backend/tests/unit/test_job_store.py::test_list_all_returns_all_jobs` covering: empty store → `[]`; mixed-status jobs → all returned; concurrent `create_job` + `list_all` is safe (no `dictionary changed size during iteration`).

## 2. Backend — JobSummary model + endpoint

- [x] 2.1 Add `JobSummary` Pydantic model in `backend/app/models/` with fields `job_id`, `filename`, `status`, `created_at`, `completed_at`, `gap_count: int | None`, `error: str | None`.
- [x] 2.2 Add `GET /api/v1/jobs` route in the appropriate router file (sibling of `GET /api/v1/jobs/{job_id}`). Implementation: `await job_store.list_all()`, map each `Job` to `JobSummary` (compute `gap_count = len(job.report.gaps) if job.status == DONE and job.report else None`), return as `list[JobSummary]`.
- [x] 2.3 Ensure heavy fields (`report`, `messages`, `state`) are absent from the response — verify via test, not by hand.
- [x] 2.4 Add integration test in `backend/tests/integration/` covering: empty store → `200 []`; jobs in each status → correct `status` and `gap_count`; FAILED job → `error` populated; payload does not contain `report`/`messages`/`state` keys; unknown query params are ignored.

## 3. Frontend — Jobs API client

- [x] 3.1 Add `fetchJobs()` to the frontend API client returning `JobSummary[]`. Type the response narrowly (only fields the UI consumes).
- [x] 3.2 Add a corresponding type definition for `JobSummary` mirroring the backend Pydantic model.

## 4. Frontend — JobListRoute

- [x] 4.1 Create `frontend/src/routes/JobListRoute.tsx` with: fetch-on-mount, loading state, error state with retry, empty state.
- [x] 4.2 Render the table with columns Created / Filename / Status / Gaps / Actions and a status badge component (DONE green, FAILED red, RUNNING/PROCESSING blue, QUEUED gray).
- [x] 4.3 Implement Created column header click to toggle sort (default desc).
- [x] 4.4 Implement filename search input (case-insensitive substring filter, client-side).
- [x] 4.5 Implement row actions per status: DONE → `[View Report]` (`/?job_id=<id>`) + `[Debug]` (`/jobs/<id>`); FAILED → `[View Error]` (expandable/tooltip); QUEUED/PROCESSING/RUNNING → `[Debug]`.
- [x] 4.6 Add manual `[Refresh]` button that re-fetches. No `setInterval`, no SSE.

## 5. Frontend — Routing & Nav

- [x] 5.1 Register `/jobs` → `JobListRoute` in the router config.
- [x] 5.2 Add `Recent Jobs` link to the header navigation component, visible on all routes.

## 6. Frontend — HomeRoute `?job_id=` hydration

- [x] 6.1 In `HomeRoute`, read `?job_id=` from the URL on mount. If present, fetch `GET /api/v1/reports/{id}` and transition straight to the existing results stage.
- [x] 6.2 On 404 from the report fetch, show inline "Report not found (server may have restarted)" banner and fall back to the upload stage.
- [x] 6.3 Confirm the existing upload flow still works when no `job_id` query param is present (no regression).

## 7. Frontend — Tests

- [x] 7.1 Component test for `JobListRoute`: renders rows, sort toggle reverses order, search filters rows, refresh re-fetches, empty/error states render correctly.
- [x] 7.2 Component test for `HomeRoute` with `?job_id=<valid>`: skips upload stage, renders results UI from fetched report.
- [x] 7.3 Component test for `HomeRoute` with `?job_id=<invalid>`: shows fallback banner, lands on upload stage.

## 8. Validation & docs

- [x] 8.1 Run `openspec validate add-jobs-list-page --strict` and resolve any issues.
- [x] 8.2 Manually verify the page in the running app: upload a doc, wait for DONE, refresh `/jobs`, click `View Report`, see results UI; click `Debug`, see debug view.
- [x] 8.3 Update `README.md` or relevant frontend docs only if user-facing usage instructions change.
