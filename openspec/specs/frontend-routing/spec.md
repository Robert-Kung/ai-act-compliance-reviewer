# frontend-routing Specification

## Purpose
TBD - created by archiving change frontend-phase1. Update Purpose after archive.
## Requirements
### Requirement: React Router Adoption
The frontend SHALL adopt `react-router-dom` for client-side routing, replacing the original `useState`-based three-state SPA in `App.tsx`. `HomeRoute` SHALL additionally support a `?job_id=<id>` URL query parameter: on mount, when the parameter is present, it fetches `GET /api/v1/reports/{id}` and enters the existing results stage directly, bypassing the upload and processing stages.

#### Scenario: Home route renders existing flow
- **WHEN** the user navigates to `/` without query parameters
- **THEN** the application renders the existing upload → processing → results SPA flow (no behavioral regression)

#### Scenario: Job debug route renders debug view
- **WHEN** the user navigates to `/jobs/{job_id}` with a valid `job_id`
- **THEN** the application fetches `GET /api/v1/jobs/{job_id}/debug` and renders the Job Detail Debug view

#### Scenario: Invalid job_id shows 404 state
- **WHEN** the user navigates to `/jobs/{job_id}` with a non-existent `job_id`
- **THEN** the application displays a 404 / "Job not found" state, not a blank page

#### Scenario: Direct URL entry is sufficient
- **WHEN** the user types `/jobs/{id}` directly into the browser address bar (no in-app navigation button)
- **THEN** the debug view loads successfully (URL-only entry, by design)

#### Scenario: Home with job_id hydrates results stage
- **WHEN** the user navigates to `/?job_id=<id>` for a DONE job
- **THEN** `HomeRoute` fetches `GET /api/v1/reports/{id}` on mount and renders the existing results UI directly, skipping the upload and processing stages

#### Scenario: Home with invalid job_id falls back
- **WHEN** the user navigates to `/?job_id=<id>` and the report fetch returns 404 (e.g., server restarted and the in-memory job is gone)
- **THEN** `HomeRoute` displays an inline "Report not found" notice and falls back to the upload stage rather than a blank page or an uncaught error

---

### Requirement: BrowserRouter Wrapping
The application root in `src/main.tsx` SHALL wrap the application tree in `<BrowserRouter>`.

#### Scenario: Routes are reachable from root
- **WHEN** the application bootstraps via `main.tsx`
- **THEN** `<BrowserRouter>` provides route context to all child components, and `<Routes>` in `App.tsx` dispatches matched routes

---

### Requirement: No shadcn/ui Dependency
The frontend SHALL NOT introduce `shadcn/ui` as a dependency in this change.

#### Scenario: Existing dependencies preserved
- **WHEN** Phase 1 ships
- **THEN** `package.json` adds only `react-router-dom`; Tailwind v4, lucide-react, and motion remain the sole UI dependencies

---

### Requirement: Jobs List Route

The frontend SHALL register a `/jobs` route rendering a `JobListRoute` component that fetches `GET /api/v1/jobs` on mount and displays the response as a table.

#### Scenario: Table renders all jobs
- **WHEN** the user navigates to `/jobs` and the endpoint returns three jobs
- **THEN** the page renders a table with three rows, each containing the job's created timestamp, filename, status badge, gap count, and action buttons

#### Scenario: Empty store shows empty state
- **WHEN** `/jobs` loads and the endpoint returns `[]`
- **THEN** the page displays an empty-state message (e.g., "No jobs yet") rather than an empty table or a blank page

#### Scenario: Fetch failure shows error state
- **WHEN** `GET /api/v1/jobs` returns a non-2xx response or the network fails
- **THEN** the page displays an inline error with a retry control, not a blank page or an uncaught exception

---

### Requirement: Jobs List Sort and Search

The `JobListRoute` SHALL allow the user to (a) toggle the Created column between descending and ascending sort, defaulting to descending; and (b) filter rows by case-insensitive substring match against the filename. Both controls SHALL operate entirely on the client.

#### Scenario: Default sort is most-recent-first
- **WHEN** the page loads with multiple jobs of differing `created_at`
- **THEN** the row with the latest `created_at` is rendered first

#### Scenario: Toggling Created header reverses order
- **WHEN** the user clicks the Created column header
- **THEN** the rows reorder to ascending `created_at`; clicking again returns to descending

#### Scenario: Filename search filters rows
- **WHEN** the user types "contract" into the search box and the list contains a job named "Master_Contract.pdf" and a job named "policy.docx"
- **THEN** only the contract row remains visible; the policy row is hidden

#### Scenario: Search is case-insensitive
- **WHEN** the user types "CONTRACT" into the search box
- **THEN** rows whose filename contains "contract" in any case are matched

---

### Requirement: Jobs List Row Actions

Each row in `JobListRoute` SHALL render action controls determined by the job's status:
- DONE: a `View Report` action that navigates to `/?job_id=<id>` and a `Debug` action that navigates to `/jobs/<id>`.
- FAILED: a `View Error` action that surfaces the job's `error` message inline (tooltip or expandable panel).
- QUEUED, PROCESSING: a `Debug` action that navigates to `/jobs/<id>`.

#### Scenario: DONE row links to results and debug
- **WHEN** a row's status is DONE
- **THEN** the row exposes both `View Report` (→ `/?job_id=<id>`) and `Debug` (→ `/jobs/<id>`) controls

#### Scenario: FAILED row exposes error
- **WHEN** a row's status is FAILED and the job's error is "rate limit exceeded"
- **THEN** the user can reveal that error message from the row without navigating away

#### Scenario: In-progress row routes to debug only
- **WHEN** a row's status is QUEUED or PROCESSING
- **THEN** the row exposes only a `Debug` control pointing at `/jobs/<id>`

---

### Requirement: Manual Refresh Only

The `JobListRoute` SHALL provide a manual refresh control and SHALL NOT poll, auto-refresh, or open an SSE/WebSocket stream against `GET /api/v1/jobs`.

#### Scenario: Refresh button re-fetches
- **WHEN** the user clicks the refresh control
- **THEN** the page re-issues `GET /api/v1/jobs` and re-renders with the new payload

#### Scenario: No background polling
- **WHEN** the user lands on `/jobs` and waits 60 seconds without interacting
- **THEN** no additional `GET /api/v1/jobs` request is issued during that interval

---

### Requirement: Recent Jobs Header Navigation

The frontend header SHALL expose a `Recent Jobs` link that routes to `/jobs`. The link SHALL be reachable from every route (Home and JobDebugRoute).

#### Scenario: Link visible on Home
- **WHEN** the user is on `/`
- **THEN** the header contains a `Recent Jobs` link that, when clicked, navigates to `/jobs`

#### Scenario: Link visible on debug view
- **WHEN** the user is on `/jobs/{some_id}`
- **THEN** the same `Recent Jobs` link is present in the header

