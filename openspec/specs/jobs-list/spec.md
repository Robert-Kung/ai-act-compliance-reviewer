# jobs-list Specification

## Purpose
TBD - created by archiving change add-jobs-list-page. Update Purpose after archive.
## Requirements
### Requirement: List Jobs Endpoint

The backend SHALL expose `GET /api/v1/jobs` returning a JSON array of `JobSummary` objects covering every job currently held by `JobStore`, regardless of status. The endpoint SHALL NOT accept filter, sort, search, or pagination query parameters in Phase 1.

#### Scenario: Empty store returns empty list
- **WHEN** `GET /api/v1/jobs` is called and `JobStore` holds no jobs
- **THEN** the response is `200 OK` with body `[]`

#### Scenario: All in-memory jobs are returned
- **WHEN** `JobStore` holds jobs in states QUEUED, PROCESSING, DONE, and FAILED
- **THEN** `GET /api/v1/jobs` returns one entry per job, with the entry's `status` field matching the job's current status

#### Scenario: Unknown query params are ignored
- **WHEN** `GET /api/v1/jobs?sort=foo&q=bar` is called
- **THEN** the response is identical to `GET /api/v1/jobs` (no 400, no filtering)

---

### Requirement: JobSummary Schema

Each `JobSummary` entry in the list response SHALL include exactly the following fields: `job_id` (string), `filename` (string), `status` (JobStatus enum), `created_at` (ISO-8601 UTC), `completed_at` (ISO-8601 UTC or null), `gap_count` (integer or null), and `error` (string or null). The full `GapReport`, agent `messages`, and `ComplianceState` SHALL NOT be present in the list payload.

#### Scenario: DONE job exposes gap_count
- **WHEN** a job with status DONE and a report containing N gaps is serialized into a `JobSummary`
- **THEN** the entry has `gap_count == N` and `completed_at` set to the job's completion timestamp

#### Scenario: Non-DONE job has null gap_count
- **WHEN** a job with status QUEUED, PROCESSING, or FAILED is serialized
- **THEN** the entry has `gap_count == null`

#### Scenario: FAILED job exposes error
- **WHEN** a job with status FAILED and `error == "rate limit exceeded"` is serialized
- **THEN** the entry has `error == "rate limit exceeded"` and `completed_at` set to the failure timestamp

#### Scenario: Heavy fields are excluded
- **WHEN** any job is serialized into a `JobSummary`
- **THEN** the entry does not contain `report`, `messages`, or `state` keys

---

### Requirement: JobStore List API

`JobStore` SHALL expose an async method `list_all()` that returns every `Job` currently in the store as a list. The method SHALL hold the store's lock while building the snapshot so it observes a consistent view. The method SHALL NOT mutate the store.

#### Scenario: Returns snapshot of all jobs
- **WHEN** `list_all()` is awaited on a store holding three jobs
- **THEN** the returned list contains exactly those three `Job` objects

#### Scenario: Concurrent mutation is safe
- **WHEN** `list_all()` runs concurrently with `create_job`, `update_status`, or eviction
- **THEN** no partially-mutated job appears in the result, and no `RuntimeError: dictionary changed size during iteration` is raised
