## Why

Analysis jobs and their reports live only in an in-memory `JobStore`, so every backend restart wipes all job history and completed reports — exactly what happened during a recent host restart. PostgreSQL already runs with a persisted volume and connection scaffolding (`app/db/session.py`) exists but is unused; we should connect them so a user's completed compliance analysis survives restarts and redeploys.

## What Changes

- Introduce a PostgreSQL-backed persistence layer for jobs, their reports, messages, and state, replacing the in-memory dict as the durable source of truth.
- Add a SQLAlchemy ORM model for `jobs` (scalar columns + JSONB for `report`, `messages`, `state`), plus Alembic migrations to create the schema.
- Wire the existing `app/db/session.py` engine/session into the persistence layer (currently dead scaffolding), fixing it to use `async_sessionmaker` (currently `sqlalchemy.orm.sessionmaker`, the wrong async factory).
- **Preserve the real `JobStore` method surface** so routers and the orchestrator are not rewritten. The real interface (verified in code) is 13 async methods: `create_job`, `get_job`, `list_all`, `update_status`, `set_report`, `set_error`, `add_message`, `set_state`, `merge_state`, `subscribe`, `unsubscribe`, `get_translation`, `set_translation`. Each is classified below as **durable**, **in-process**, or **cache**.
- **Keep the WebSocket pub/sub in-process**: `_queues` (`subscribe`/`unsubscribe` + `add_message` fan-out) stays an in-memory `asyncio.Queue` registry on the store instance — queues are inherently per-process and are **not** persisted. `add_message` becomes persist-then-fanout.
- **`get_job` returns a detached snapshot** (DB hydration), not a live mutable reference. Callers that mutate-then-observe must re-fetch; the contract is documented and tested. (Today all callsites already re-fetch.)
- On startup, reconcile jobs left in `QUEUED`/`PROCESSING` at shutdown by marking them `FAILED` (interrupted) — per the user's decision `state` is persisted as data, not as a resumable checkpoint, so interrupted pipelines do not resume.
- **Append-only retention**: reports + job metadata are never auto-deleted (this is a compliance/audit tool). Only the large `messages`/`state` blobs may be bounded, and any blob trimming is logged. (Replaces the original LRU-eviction-at-100.)
- `report_translations` remains an **in-memory cache only** (re-translated on demand) — explicitly not persisted.
- On report deserialization failure (schema drift), **never silently degrade to an empty report**: preserve the raw JSONB, mark the job as unreadable, log loudly, surface a format error to the UI. Zeroing a completed analysis's findings is unacceptable in a compliance tool.

## Capabilities

### New Capabilities
- `job-persistence`: Durable storage of compliance analysis jobs, reports, and agent messages in PostgreSQL, surviving backend restarts; defines the schema, the persistence-backed JobStore contract, startup reconciliation of interrupted jobs, and retention behavior.

### Modified Capabilities
<!-- None. `jobs-list` still returns "every job held by JobStore"; the contract is unchanged — JobStore simply becomes durable. The orchestrator and routers keep the same JobStore interface. -->

## Impact

- **Code**: `backend/app/services/job_store.py` (durable methods become DB-backed; `_queues` pub/sub + translation cache stay in-process), `backend/app/db/session.py` (now imported/used; fixed to `async_sessionmaker`, single shared engine), new `backend/app/db/models.py` (ORM), `backend/app/main.py` (lifespan: startup reconciliation + engine disposal).
- **Schema/migrations**: new `backend/alembic.ini` + `backend/migrations/` (none exist yet); deps already present (`sqlalchemy>=2.0.30`, `asyncpg>=0.29.0`, `alembic>=1.13.0`).
- **Data model**: serialize with `model_dump(mode="json")` (enums + tz-aware datetimes are not JSON-native under plain `model_dump`). `ComplianceState` is a TypedDict containing nested pydantic (`GapReport`, `ComplianceGap`) + `messages` — needs an explicit (de)serializer. `document_text` (≤10MB input) is stored once, **excluded** from the per-step persisted `state` blob to avoid multi-MB row rewrites on every `merge_state`.
- **Config/infra**: uses existing `POSTGRES_DSN` and the running `postgres` service + `postgres_data` volume; `alembic upgrade head` must gate app boot (compose `depends_on`/entrypoint), and the lifespan must handle DB-unreachable-at-boot with a clear error.
- **Tests**: JSONB is Postgres-only — the current `sqlite+aiosqlite` test DSN cannot work (and `aiosqlite` isn't installed). Tests must run against a real Postgres (testcontainer or CI service). Existing integration tests (`jobs`, `debug`, `reports` endpoints) all break the moment JobStore touches the DB and must be brought into scope.
