## ADDED Requirements

### Requirement: Expanded Job State Persistence
The backend `Job` dataclass in `app/services/job_store.py` SHALL persist all intermediate pipeline state, not only the final report and messages.

#### Scenario: Analyzer output persisted
- **WHEN** the System Analyzer agent completes successfully
- **THEN** `job.system_features` and `job.intended_purpose` are written to the in-memory `Job` via `JobStore.set_features()` and `JobStore.set_intended_purpose()`

#### Scenario: Retriever output persisted
- **WHEN** the Legal Retriever agent completes successfully
- **THEN** `job.retrieval_results` (mapping feature_name to list of LegalChunks) is written via `JobStore.set_retrieval_results()`

#### Scenario: Auditor output persisted
- **WHEN** the Compliance Auditor agent completes successfully
- **THEN** `job.compliance_gaps` is written via `JobStore.set_compliance_gaps()`

#### Scenario: Retry counters tracked on Job
- **WHEN** the pipeline executes
- **THEN** `job.iteration_count` and `job.context_retry_count` reflect the orchestrator state at job completion

---

### Requirement: Job Debug Snapshot Endpoint
The backend SHALL expose a single endpoint `GET /api/v1/jobs/{job_id}/debug` returning a `JobDebugSnapshot` aggregating all observability data for one job.

#### Scenario: Valid job_id returns snapshot
- **WHEN** the client GETs `/api/v1/jobs/{job_id}/debug` for an existing job
- **THEN** the response is a `JobDebugSnapshot` JSON object containing job metadata, all intermediate agent outputs, messages, and counters

#### Scenario: Missing job_id returns 404
- **WHEN** the client GETs `/api/v1/jobs/{job_id}/debug` for a non-existent job
- **THEN** the response is HTTP 404 with an error detail

#### Scenario: Partial snapshot returned on mid-pipeline failure
- **WHEN** the pipeline failed mid-flow (e.g., Retriever errored)
- **THEN** the snapshot returns the populated fields for completed agents and `null` for fields not yet populated; the endpoint does NOT return 5xx

#### Scenario: Single endpoint, not multiple
- **WHEN** the debug API is invoked
- **THEN** all debug data is returned in one response; the API SHALL NOT require multiple round-trips for separate observability resources in Phase 1

---

### Requirement: Job Store LRU Eviction
The in-memory `JobStore` SHALL implement a maximum capacity with LRU eviction to prevent unbounded memory growth.

#### Scenario: Capacity limit enforced
- **WHEN** the number of jobs in `JobStore` exceeds `max_jobs` (default 100)
- **THEN** the least recently completed job is evicted to make room for new jobs

#### Scenario: Running jobs not evicted
- **WHEN** eviction is triggered
- **THEN** only jobs with status DONE or FAILED are eligible for eviction; RUNNING and QUEUED jobs are preserved
