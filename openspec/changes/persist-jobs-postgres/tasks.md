## 1. Schema & Migrations

- [ ] 1.1 Add `backend/app/db/models.py`: `jobs` ORM model — scalar columns `job_id` PK, `filename`, `status`, `created_at` (timestamptz), `completed_at` (timestamptz), `error`, `document_text` (text, written once at intake); JSONB columns `report`, `messages`, `state` (state excludes `document_text`)
- [ ] 1.2 Add a declarative `Base`; expose its metadata from `app/db/session.py` for Alembic
- [ ] 1.3 Fix `app/db/session.py`: switch `sqlalchemy.orm.sessionmaker` → `async_sessionmaker`; single shared engine with lazy init so tests can override the DSN before engine creation
- [ ] 1.4 Initialize Alembic: `backend/alembic.ini` + `backend/migrations/env.py` wired to `settings.postgres_dsn` (async) and `Base.metadata`
- [ ] 1.5 Generate the initial migration; verify `alembic upgrade head` against the running `postgres` service
- [ ] 1.6 Gate app boot on migrations: compose `depends_on`/entrypoint runs `alembic upgrade head` before the backend serves; fail fast if tables absent

## 2. Serialization Helpers

- [ ] 2.1 `GapReport`/`AgentMessage` ⇄ JSONB using `model_dump(mode="json")` (enums + tz-aware datetimes are not JSON-native otherwise)
- [ ] 2.2 Explicit `ComplianceState` (de)serializer that walks nested `final_report` (GapReport), `compliance_gaps` (list[ComplianceGap]), and `messages`; excludes `document_text` from the persisted blob
- [ ] 2.3 Row→`Job` dataclass hydration (deep, detached snapshot) + the reverse for writes
- [ ] 2.4 Report-reload guard: on `model_validate` failure, preserve raw JSONB, mark job unreadable, log; never substitute an empty `GapReport` (D7)

## 3. DB-backed JobStore (real 13-method surface)

- [ ] 3.1 `create_job`, `get_job` (detached snapshot), `list_all` — committed reads; `list_all` ordering preserved
- [ ] 3.2 `update_status`, `set_report`, `set_error` — committed updates; `completed_at` stamped on DONE (update_status) and FAILED (set_error), matching current semantics
- [ ] 3.3 `set_state`, `merge_state` — `merge_state` via JSONB merge (`state || :partial`) or row-locked read-modify-write to avoid lost updates; persist per-step minus `document_text`
- [ ] 3.4 `add_message` — persist the message (append to JSONB array) AND fan out to live subscriber queues (`put_nowait`)
- [ ] 3.5 Keep `subscribe`/`unsubscribe` and the `_queues: dict[str, list[asyncio.Queue]]` registry in-process on the store; do NOT persist them, do NOT delete them when removing the old `_jobs` dict
- [ ] 3.6 `get_translation`/`set_translation` + `report_translations` stay an in-memory cache (not persisted)
- [ ] 3.7 Remove the in-memory `_jobs` dict and LRU eviction; replace with append-only retention (D5) — reports/metadata never auto-deleted; optional blob-trim excludes active jobs and logs

## 4. App Lifecycle & Reconciliation

- [ ] 4.1 FastAPI lifespan in `app/main.py`: dispose the shared engine on shutdown
- [ ] 4.2 On startup: `UPDATE jobs SET status='FAILED', error='interrupted by restart', completed_at=now() WHERE status IN ('QUEUED','PROCESSING')`, wrapped in try/except with a clear log
- [ ] 4.3 DB-unreachable-at-boot: hard-fail startup with an explicit error (don't boot into a broken half-state)

## 5. Tests (against a real Postgres — JSONB is Postgres-only)

- [ ] 5.1 DB fixture: real Postgres via testcontainer or CI service; replace the broken `sqlite+aiosqlite` DSN (add `aiosqlite` only if choosing the `JSON().with_variant(JSONB)` path instead)
- [ ] 5.2 Job + report + messages + state survive a simulated restart (new store instance reads persisted rows)
- [ ] 5.3 Startup reconciliation flips `QUEUED`/`PROCESSING` → `FAILED`; leaves `DONE`/`FAILED` untouched
- [ ] 5.4 `get_job` snapshot-not-live contract (F2): mutating a returned `Job` does not write through; re-fetch reflects writes
- [ ] 5.5 JSONB round-trip fidelity (F6): tz-aware datetime equality, enum round-trip, nested `GapReport`/`ComplianceGap` inside `state`
- [ ] 5.6 `merge_state` overlay correctness over DB (partial overlay, init-when-none, no-op on missing); assert `document_text` is NOT rewritten per `merge_state`
- [ ] 5.7 `add_message` persists AND fans out to a live subscriber queue
- [ ] 5.8 WebSocket replay after restart: persisted messages replay in order; a reconciled-FAILED job's stream closes cleanly
- [ ] 5.9 Report-reload guard (D7): corrupt stored report does NOT surface as `gap_count=0`/DONE; list + report endpoints stay correct
- [ ] 5.10 Append-only retention: reports retained well beyond 100; optional blob-trim spares active jobs and logs
- [ ] 5.11 `report_translations` empty after reload; regenerates from persisted report without error
- [ ] 5.12 Migrate existing integration tests to the DB fixture: `jobs` list, `debug` endpoint (`JobDebugSnapshot.from_job` reads `state`), `reports` endpoint
- [ ] 5.13 DB-down-at-startup behavior (F7)

## 6. Verification

- [ ] 6.1 Full backend test suite green against the Postgres fixture
- [ ] 6.2 Manual: create a job, restart the backend container, confirm the job/report is still listed at `GET /api/v1/jobs` and retrievable; confirm a job left mid-run shows as FAILED with a clear reason
