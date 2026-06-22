## Context

`JobStore` ([backend/app/services/job_store.py](../../../backend/app/services/job_store.py)) is an async-safe in-memory dict (`self._jobs: dict[str, Job]`) with LRU eviction at 100 jobs. Its docstring already names the intended end state: "In production, this would be backed by PostgreSQL." A recent host restart destroyed all job history, confirming the gap.

Scaffolding already exists but is unused:
- [backend/app/db/session.py](../../../backend/app/db/session.py): async engine + `async_session` sessionmaker + `get_db()` FastAPI dependency — imported nowhere.
- `sqlalchemy>=2.0.30`, `asyncpg>=0.29.0`, `alembic>=1.13.0` already in `requirements.txt`.
- `postgres` service runs with persisted `postgres_data` volume; `POSTGRES_DSN` is configured.

The `Job` dataclass holds plain scalars plus three rich structures: `report` (`GapReport` pydantic model), `messages` (`list[AgentMessage]`), and `state` (LangGraph `ComplianceState` TypedDict, partial until the pipeline completes). `report_translations` is an explicit cache.

## Goals / Non-Goals

**Goals:**
- Jobs, reports, and messages survive backend restart and redeploy.
- Keep the `JobStore` public async interface byte-for-byte compatible so routers/orchestrator are untouched.
- Establish Alembic migrations as the schema source of truth.
- Reconcile interrupted (`QUEUED`/`PROCESSING`) jobs to `FAILED` on startup.

**Non-Goals:**
- Resuming an interrupted analysis pipeline mid-flight. **User decision:** `state` is persisted as data, not as a resumable LangGraph checkpoint. Interrupted (`QUEUED`/`PROCESSING`) jobs are reconciled to `FAILED` on startup. (The LangGraph Postgres checkpointer was considered and explicitly deferred to a separate future change — see D6.)
- Persisting `report_translations` (stays an in-memory cache; regenerated on demand).
- Multi-instance horizontal scaling / distributed locking (single backend instance assumed). **Recorded constraint:** the `_queues` WebSocket pub/sub is in-process only; a second replica would not see messages produced on the first. Horizontal scaling requires moving pub/sub to Postgres LISTEN/NOTIFY or Redis — out of scope here.
- Report export/download, job deletion, and re-run — real adjacent needs surfaced in review, deferred to separate changes (see proposal "NOT in scope").

## Decisions

### D1: Persist rich fields as JSONB, scalars as columns
Store `job_id` (PK), `filename`, `status`, `created_at`, `completed_at`, `error` as typed columns; store `report`, `messages`, and `state` as JSONB serialized from their pydantic/TypedDict shapes.
- **Why**: `GapReport` and `AgentMessage` are pydantic models with `model_dump_json` / `model_validate` already available — round-tripping JSONB is trivial and avoids modeling a deep relational schema (gaps, citations, sub-objects) that no query needs. The list endpoint only filters/sorts on the scalar columns.
- **Alternative considered**: Fully normalized tables for reports/gaps/messages. Rejected — high migration cost, no query benefit, brittle to `GapReport` schema evolution.
- **Trade-off**: Can't SQL-query inside reports. Acceptable — no requirement needs it; `gap_count` for the list view is derived from the report JSON at read time (or denormalized into a column if it shows up hot).

### D2: One `jobs` table; messages as JSONB array; `state` minus `document_text`
Single `jobs` table. `report`, `messages`, and `state` are JSONB columns. `add_message` does a read-modify-write append on the `messages` array.
- **Write-amplification reality (from review):** the cost driver is not `messages` (~9-11 small rows/job) but `merge_state`, which fires per node and whose `state` carries `document_text` (≤10MB input) plus all retrieval results. Rewriting a multi-MB row 4-6× per job is the real I/O.
- **Mitigation (compatible with "persist state as data"):** store `document_text` once (its own column, written at intake) and **exclude it from the per-step persisted `state` blob** — reconstruct on read if a consumer needs it. This keeps `state` persisted per-step (user's choice) while removing the 10MB-per-node rewrite.
- **Escape hatch:** promote `messages` to an append-only `job_messages` table if array-rewrite cost shows up; not needed at current volume.

### D3: DB-backed JobStore keeps the REAL async method surface
Reimplement the verified 13 methods over `async_session`, returning the existing `Job` dataclass hydrated from rows. Classify each:
- **Durable (DB):** `create_job`, `get_job`, `list_all`, `update_status`, `set_report`, `set_error`, `set_state`, `merge_state`, `add_message` (persist half).
- **In-process (never persisted):** `subscribe`, `unsubscribe`, the `_queues` registry, and `add_message`'s fan-out half (`put_nowait` to live queues). Queues die with the process by design.
- **Cache (in-memory):** `get_translation`, `set_translation`, `report_translations`.
- **`get_job` contract change:** today it returns a **live mutable reference**; `list_all` returns shallow `replace()` copies. DB hydration returns a **detached snapshot** — mutate-then-observe no longer works; callers re-fetch (all current callsites already do). Document and pin with a test.
- **Concurrency:** the per-row read-modify-write on JSONB (`merge_state`, `add_message`) is no longer protected by the in-process `asyncio.Lock` against the DB. Use a single transaction per mutation; for `merge_state` use `UPDATE ... SET state = state || :partial` (JSONB merge) or row-lock the read-modify-write to avoid lost updates.
- **Alternative considered:** expose `AsyncSession` via `get_db()` DI. Rejected — would rewrite every router/orchestrator, violating the stable-interface requirement.

### D4: Engine lifecycle + startup reconciliation in `main.py`
FastAPI lifespan handler: (a) reconcile — `UPDATE jobs SET status='FAILED', error='interrupted by restart', completed_at=now() WHERE status IN ('QUEUED','PROCESSING')`; (b) dispose the engine on shutdown. Reconciliation runs once per process start, before serving traffic (lifespan completes before FastAPI serves).
- **DB-down-at-boot:** wrap reconciliation in try/except with a clear log; a persistence feature should hard-fail startup if Postgres is unreachable (state it explicitly rather than booting into a broken half-state).
- **Single shared engine:** `session.py` owns one engine (lazy init so tests can override the DSN before creation); the store imports it; lifespan disposes that same engine.
- **`async_sessionmaker` fix:** `session.py` currently uses `sqlalchemy.orm.sessionmaker` — switch to `async_sessionmaker`.

### D5: Append-only retention (no auto-delete of reports)
This is a compliance/audit tool — completed reports + job metadata are **never auto-deleted**. The original LRU-eviction-at-100 is removed entirely.
- If growth must be bounded, bound only the large `messages`/`state` blobs (e.g. null them on jobs older than a configurable age), never the report or metadata, and `log()` what was trimmed.
- **Active-job guard (from review):** any blob-trimming query must exclude `QUEUED`/`PROCESSING` jobs (port the existing "active jobs immune" invariant). A naive `DELETE/UPDATE WHERE created_at < ...` would hit running jobs.

### D6: LangGraph Postgres checkpointer — deferred, not dismissed
Reviewers flagged that persisting `state` as data while refusing to resume is a cost-without-value pattern, and that `langgraph.checkpoint.postgres` would turn interrupted jobs into resumable ones. Per user decision we keep persist-as-data now; the checkpointer is a candidate **separate** change if resume becomes a requirement. Recorded so the next engineer doesn't end up persisting `state` twice in two formats.

### D7: No silent degrade-to-empty on report reload
If a stored `report` JSONB fails `model_validate` (schema drift), do **not** substitute an empty `GapReport`. The list endpoint derives `gap_count`/`language` from the report; an empty report would render a completed analysis as "0 findings" — silent misreporting of a compliance result, worse than an error. Preserve the raw JSONB, mark the job unreadable (distinct error/state), log loudly, and surface "report format error" to the UI.

### D8: Test against real Postgres
JSONB is Postgres-dialect-only; the `sqlite+aiosqlite` test DSN cannot create JSONB columns and `aiosqlite` isn't installed. Run the suite against a real Postgres (testcontainer or CI service), or use `JSON().with_variant(JSONB, "postgresql")` if SQLite-speed tests are wanted — but the canonical path is real Postgres for fidelity. Every existing integration test that uses `async_client` (`jobs`, `debug`, `reports`) must be migrated to the DB fixture.

## Risks / Trade-offs

- **JSONB schema drift** (a persisted `GapReport` no longer matching the current pydantic model after a code change) → Use `model_validate` with tolerant defaults; on validation failure, surface the job as readable metadata with a degraded/empty report rather than 500-ing the list endpoint.
- **Migrations not run on deploy** → leaves the app pointing at an empty/missing schema → Run `alembic upgrade head` as a deploy/start step (entrypoint or documented in compose); fail fast with a clear error if tables are absent.
- **Test suite assumes a fresh in-memory store** → Provide a DB fixture using a transactional rollback per test or an ephemeral schema; document the test DB requirement.
- **Write amplification from per-message JSONB array rewrites** (D2) → Acceptable at current scale; D2 names the escape hatch (separate table) if it bites.
- **Hidden coupling on LRU-100 behavior** in tests/callers → Audit for assumptions on eviction before swapping to retention.

## Migration Plan

1. Add ORM models + `alembic.ini` + `migrations/` with an initial migration creating the schema.
2. Implement the DB-backed `JobStore` behind the unchanged interface; keep the in-memory implementation deletable in one commit (no dual-write period needed — there is no existing persisted data to migrate).
3. Add the lifespan reconciliation + engine disposal in `main.py`.
4. Run `alembic upgrade head` against the running `postgres` service; deploy.
5. **Rollback**: revert the JobStore to the in-memory implementation (git revert); the Postgres tables can be left in place harmlessly or dropped via `alembic downgrade`.

## Open Questions

- Resolved by review + user decisions: scope = persist-all (not report-first); `state` = persist-as-data per-step (D2 mitigates the `document_text` cost); retention = append-only (D5).
- Does `gap_count` need to be a denormalized column for the list endpoint, or is deriving it from report JSON at read time fast enough? Start derived; denormalize only if the list endpoint shows latency.
- Blob-trimming policy for `messages`/`state` on very old jobs: age-based vs never. Default: never trim until growth is shown to be a problem; when added, exclude active jobs and log.
