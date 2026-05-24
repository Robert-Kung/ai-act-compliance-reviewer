# frontend-routing Specification

## Purpose
TBD - created by archiving change frontend-phase1. Update Purpose after archive.
## Requirements
### Requirement: React Router Adoption
The frontend SHALL adopt `react-router-dom` for client-side routing, replacing the existing `useState`-based three-state SPA in `App.tsx`.

#### Scenario: Home route renders existing flow
- **WHEN** the user navigates to `/`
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

