# job-persistence Specification

## Purpose
TBD - created by archiving change persist-jobs-postgres. Update Purpose after archive.
## Requirements
### Requirement: Durable Job Storage

The `JobStore` SHALL persist every job to PostgreSQL such that all jobs and their associated data survive a backend process restart. A job's persisted fields SHALL include `job_id`, `filename`, `status`, `created_at`, `completed_at`, and `error`.

#### Scenario: Job survives backend restart
- **WHEN** a job is created and the backend process is restarted
- **THEN** the job is still retrievable via `JobStore.get(job_id)` with the same `job_id`, `filename`, `status`, `created_at`, and `error` it had before the restart

#### Scenario: Completed report survives restart
- **WHEN** a job reaches status `DONE` with a `GapReport` and the backend is restarted
- **THEN** `JobStore.get(job_id)` returns the job with its full `GapReport` reconstructed identically (same gaps, same fields)

#### Scenario: Agent messages survive restart
- **WHEN** a job has accumulated agent `messages` and the backend is restarted
- **THEN** the persisted messages are reloaded in their original order

### Requirement: Stable JobStore Interface

The persistence-backed `JobStore` SHALL expose the same async method surface used by routers and the orchestrator — the real 13 methods `create_job`, `get_job`, `list_all`, `update_status`, `set_report`, `set_error`, `add_message`, `set_state`, `merge_state`, `subscribe`, `unsubscribe`, `get_translation`, `set_translation` — with unchanged signatures, so that no router or orchestrator code requires modification.

#### Scenario: Existing callers unchanged
- **WHEN** the persistence layer replaces the in-memory dict
- **THEN** the `documents`, `agents`, and `reports` routers and the orchestrator pipeline continue to function without source changes (verified against the real callsites)

#### Scenario: get_job returns a detached snapshot
- **WHEN** a caller obtains a `Job` from `get_job` and then a separate `add_message`/`merge_state`/`set_report` writes to that job
- **THEN** the previously returned object does NOT reflect the new write, and a subsequent `get_job` returns a fresh snapshot that does

#### Scenario: Concurrent access remains safe
- **WHEN** multiple coroutines create and update the same job concurrently (including `merge_state` overlays and `add_message` appends)
- **THEN** no write is lost or corrupted, and each `get_job`/`list_all` reflects a consistent committed state

### Requirement: In-Process Streaming Pub/Sub Preserved

The WebSocket pub/sub (`subscribe`, `unsubscribe`, and the `add_message` fan-out to live `asyncio.Queue` subscribers) SHALL remain an in-process registry on the store instance and SHALL NOT be persisted. `add_message` SHALL both persist the message and fan it out to live subscribers.

#### Scenario: Message is persisted and delivered live
- **WHEN** `add_message` is called for a job with an active subscriber
- **THEN** the message is written to the job's durable message log AND delivered to the subscriber's live queue

#### Scenario: Reconnect after restart replays from persistence
- **WHEN** a client reconnects to a job's stream after a backend restart
- **THEN** previously persisted messages replay in order, and if the job was reconciled to `FAILED` the stream closes cleanly

### Requirement: Interrupted Job Reconciliation

On backend startup, the system SHALL mark any job persisted in `QUEUED` or `PROCESSING` status as `FAILED` with an error indicating the job was interrupted, because an in-flight analysis pipeline cannot be resumed.

#### Scenario: Processing job marked failed after restart
- **WHEN** a job is in `PROCESSING` status at shutdown and the backend restarts
- **THEN** on startup the job's status becomes `FAILED`, its `error` indicates it was interrupted, and `completed_at` is set

#### Scenario: Done and failed jobs untouched
- **WHEN** the backend restarts
- **THEN** jobs already in `DONE` or `FAILED` status retain their status, report, and error unchanged

### Requirement: Translation Cache Not Persisted

The `report_translations` field SHALL remain an in-memory cache only and SHALL NOT be persisted; translations are regenerated on demand after a restart.

#### Scenario: Translations regenerated after restart
- **WHEN** a job had cached `report_translations` and the backend is restarted
- **THEN** `JobStore.get(job_id)` returns the job with an empty `report_translations`, and a subsequent translation request regenerates the translated copy from the persisted source report

### Requirement: Schema Migrations

The database schema SHALL be created and evolved through Alembic migrations checked into the repository, runnable against the configured `POSTGRES_DSN`.

#### Scenario: Fresh database is migratable
- **WHEN** Alembic migrations are run against an empty database
- **THEN** the job, report, and message tables are created and the backend can persist and read jobs without error

### Requirement: Report Reload Never Silently Degrades

When a persisted `report` fails to deserialize (schema drift), the system SHALL NOT substitute an empty report. It SHALL preserve the raw stored data, mark the job as having an unreadable report, log the failure, and surface a format error rather than presenting the analysis as having zero findings.

#### Scenario: Corrupt report does not read as zero findings
- **WHEN** a `DONE` job's stored report fails `model_validate`
- **THEN** the jobs list does NOT show `gap_count = 0` for that job, the report endpoint does NOT return `202 still-processing`, and the failure is logged with the job id

### Requirement: Append-Only Retention of Reports

Completed reports and job metadata SHALL NOT be auto-deleted (this is a compliance/audit tool). Any bounding of storage SHALL apply only to the large `messages`/`state` blobs, SHALL exclude active (`QUEUED`/`PROCESSING`) jobs, and SHALL be logged.

#### Scenario: Old reports are retained
- **WHEN** the job count grows well beyond the previous in-memory limit of 100
- **THEN** every completed report and its metadata remain retrievable; none are auto-deleted

#### Scenario: Blob trimming spares active jobs and is logged
- **WHEN** an optional blob-trimming policy runs
- **THEN** it never modifies `QUEUED`/`PROCESSING` jobs, it never removes report/metadata, and the count of trimmed blobs is logged

