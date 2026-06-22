"""PostgreSQL-backed job store for compliance analysis jobs.

Durable data (job metadata, report, messages, state) lives in the `jobs` table
so jobs survive backend restarts. The WebSocket pub/sub (`_queues`) and the
translation cache stay in-process — queues are inherently per-process and
translations are a regenerable cache (design D3).

The public async method surface is unchanged from the previous in-memory
implementation so routers and the orchestrator are untouched. NOTE: `get_job`
returns a detached snapshot hydrated from the DB — mutating it does not write
through; re-fetch to observe later writes (design D3 / F2).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

import structlog
from sqlalchemy import select, update

from app.db.models import JobRow
from app.db.serialization import (
    extract_document_text,
    messages_from_jsonb,
    messages_to_jsonb,
    report_from_jsonb,
    report_to_jsonb,
    state_from_jsonb,
    state_to_jsonb,
)
from app.db.session import get_sessionmaker
from app.models import JobStatus
from app.models.agent import AgentMessage
from app.models.report import GapReport

if TYPE_CHECKING:  # pragma: no cover
    from app.services.orchestrator import ComplianceState


_log = structlog.get_logger()

_ACTIVE_STATUSES = (JobStatus.QUEUED, JobStatus.PROCESSING)


def _utcnow() -> datetime:
    """Timezone-aware UTC now (replaces deprecated datetime.utcnow())."""
    return datetime.now(timezone.utc)


@dataclass
class Job:
    """A single compliance analysis job (in-memory view, hydrated from a row)."""

    job_id: str
    filename: str
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = field(default_factory=_utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    report: Optional[GapReport] = None
    # locale → machine-translated copy of `report`. In-process cache only,
    # regenerated on demand after restart (not persisted).
    report_translations: dict[str, GapReport] = field(default_factory=dict)
    messages: list[AgentMessage] = field(default_factory=list)
    # LangGraph ComplianceState (partial until the pipeline completes).
    state: Optional["ComplianceState"] = None
    # True when the stored report failed to deserialize (D7) — surfaced instead
    # of silently presenting an empty report.
    report_unreadable: bool = False


def _row_to_job(row: JobRow, translations: dict[str, GapReport]) -> Job:
    """Hydrate a detached Job snapshot from a row (deep — no shared refs)."""
    report, unreadable = report_from_jsonb(row.report, row.job_id)
    return Job(
        job_id=row.job_id,
        filename=row.filename,
        status=JobStatus(row.status),
        created_at=row.created_at,
        completed_at=row.completed_at,
        error=row.error,
        report=report,
        report_translations=dict(translations),
        messages=messages_from_jsonb(row.messages),
        state=state_from_jsonb(row.state, row.document_text),
        report_unreadable=row.report_unreadable or unreadable,
    )


class JobStore:
    """PostgreSQL-backed job store. Pub/sub queues and translations stay in-process."""

    def __init__(self) -> None:
        # In-process only: never persisted, survive only within this process.
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._translations: dict[str, dict[str, GapReport]] = {}
        self._lock = asyncio.Lock()

    # --- Durable (DB-backed) ------------------------------------------------

    async def create_job(self, job_id: str, filename: str) -> Job:
        now = _utcnow()
        async with get_sessionmaker()() as session:
            session.add(
                JobRow(
                    job_id=job_id,
                    filename=filename,
                    status=JobStatus.QUEUED.value,
                    created_at=now,
                    messages=[],
                )
            )
            await session.commit()
        return Job(job_id=job_id, filename=filename, status=JobStatus.QUEUED, created_at=now)

    async def get_job(self, job_id: str) -> Optional[Job]:
        async with get_sessionmaker()() as session:
            row = await session.get(JobRow, job_id)
            if row is None:
                return None
            return _row_to_job(row, self._translations.get(job_id, {}))

    async def list_all(self) -> list[Job]:
        # Only the lightweight columns the JobSummary view needs — NOT the heavy
        # `messages`/`state` JSONB blobs, which grow unbounded under append-only
        # retention + per-step state persistence. (report is still loaded for
        # gap_count/language; denormalizing those is a future optimization.)
        cols = (
            JobRow.job_id,
            JobRow.filename,
            JobRow.status,
            JobRow.created_at,
            JobRow.completed_at,
            JobRow.error,
            JobRow.report,
            JobRow.report_unreadable,
        )
        async with get_sessionmaker()() as session:
            rows = (await session.execute(select(*cols).order_by(JobRow.created_at))).all()
        out: list[Job] = []
        for r in rows:
            report, unreadable = report_from_jsonb(r.report, r.job_id)
            out.append(
                Job(
                    job_id=r.job_id,
                    filename=r.filename,
                    status=JobStatus(r.status),
                    created_at=r.created_at,
                    completed_at=r.completed_at,
                    error=r.error,
                    report=report,
                    report_translations=dict(self._translations.get(r.job_id, {})),
                    messages=[],  # not hydrated in the list view
                    state=None,  # not hydrated in the list view
                    report_unreadable=r.report_unreadable or unreadable,
                )
            )
        return out

    async def update_status(self, job_id: str, status: JobStatus):
        values: dict[str, Any] = {"status": status.value}
        if status == JobStatus.DONE:
            values["completed_at"] = _utcnow()
        async with get_sessionmaker()() as session:
            await session.execute(update(JobRow).where(JobRow.job_id == job_id).values(**values))
            await session.commit()

    async def set_report(self, job_id: str, report: GapReport):
        async with get_sessionmaker()() as session:
            await session.execute(
                update(JobRow)
                .where(JobRow.job_id == job_id)
                .values(report=report_to_jsonb(report), report_unreadable=False)
            )
            await session.commit()

    async def set_report_and_complete(self, job_id: str, report: GapReport):
        """Atomically persist the report AND mark the job DONE in one transaction.

        Splitting these into separate commits risks a job stuck PROCESSING with a
        valid report (which a later restart would then mask as FAILED).
        """
        async with get_sessionmaker()() as session:
            await session.execute(
                update(JobRow)
                .where(JobRow.job_id == job_id)
                .values(
                    report=report_to_jsonb(report),
                    report_unreadable=False,
                    status=JobStatus.DONE.value,
                    completed_at=_utcnow(),
                )
            )
            await session.commit()

    async def set_error(self, job_id: str, error: str):
        async with get_sessionmaker()() as session:
            row = await session.get(JobRow, job_id)
            if row is None:
                return
            row.status = JobStatus.FAILED.value
            row.error = error
            if row.completed_at is None:
                row.completed_at = _utcnow()
            await session.commit()

    async def add_message(self, job_id: str, message: AgentMessage):
        """Persist the message (append to the JSONB array) AND fan out to subscribers."""
        async with get_sessionmaker()() as session:
            row = await session.get(JobRow, job_id, with_for_update=True)
            if row is None:
                return
            # Reassign (not in-place append) so SQLAlchemy detects the JSONB change.
            row.messages = list(row.messages or []) + messages_to_jsonb([message])
            await session.commit()
        # Fan out to live in-process subscribers (snapshot under lock).
        async with self._lock:
            queues = list(self._queues.get(job_id, []))
        for queue in queues:
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass

    async def set_state(self, job_id: str, state: "ComplianceState"):
        """Overwrite the entire ComplianceState snapshot (document_text stored separately)."""
        async with get_sessionmaker()() as session:
            row = await session.get(JobRow, job_id, with_for_update=True)
            if row is None:
                return
            doc = extract_document_text(dict(state))
            if doc is not None:
                row.document_text = doc
            row.state = state_to_jsonb(dict(state))
            await session.commit()

    async def merge_state(self, job_id: str, partial: dict[str, Any]):
        """Merge a partial ComplianceState delta into the stored state.

        Row-locked read-modify-write to avoid lost updates against concurrent
        writers. LangGraph reducers already produced the per-node delta, so a
        shallow update is correct: each agent overwrites the keys it owns.
        """
        async with get_sessionmaker()() as session:
            row = await session.get(JobRow, job_id, with_for_update=True)
            if row is None:
                return
            doc = extract_document_text(partial)
            if doc is not None:
                row.document_text = doc
            partial_jsonb = state_to_jsonb(partial) or {}
            if row.state is None:
                row.state = partial_jsonb
            else:
                merged = dict(row.state)
                merged.update(partial_jsonb)
                row.state = merged
            await session.commit()

    # --- In-process cache: translations ------------------------------------

    async def get_translation(self, job_id: str, locale: str) -> Optional[GapReport]:
        async with self._lock:
            return self._translations.get(job_id, {}).get(locale)

    async def set_translation(self, job_id: str, locale: str, report: GapReport):
        async with self._lock:
            self._translations.setdefault(job_id, {})[locale] = report

    # --- In-process pub/sub: streaming queues -------------------------------

    async def subscribe(self, job_id: str) -> Optional[asyncio.Queue]:
        """Subscribe to real-time messages for a job. Returns a Queue, or None if unknown."""
        async with get_sessionmaker()() as session:
            exists = await session.get(JobRow, job_id)
        if exists is None:
            return None
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._queues.setdefault(job_id, []).append(queue)
        return queue

    async def unsubscribe(self, job_id: str, queue: asyncio.Queue):
        async with self._lock:
            if job_id in self._queues:
                try:
                    self._queues[job_id].remove(queue)
                except ValueError:
                    pass
                if not self._queues[job_id]:
                    self._queues.pop(job_id, None)

    # --- Maintenance --------------------------------------------------------

    async def reconcile_interrupted(self) -> int:
        """Flip jobs left QUEUED/PROCESSING (interrupted by a restart) to FAILED.

        Returns the number of jobs reconciled. Called once on startup.
        """
        async with get_sessionmaker()() as session:
            result = await session.execute(
                update(JobRow)
                .where(JobRow.status.in_([s.value for s in _ACTIVE_STATUSES]))
                .values(
                    status=JobStatus.FAILED.value,
                    error="interrupted by restart",
                    completed_at=_utcnow(),
                )
            )
            await session.commit()
            count = result.rowcount or 0
        if count:
            _log.info("jobs_reconciled_interrupted", count=count)
        return count

    async def trim_blobs(self, older_than: datetime) -> int:
        """Optional: null out `messages`/`state` blobs for terminal jobs older than
        a cutoff. Reports + metadata are NEVER deleted (append-only, D5). Active
        jobs are immune. Logs the count trimmed."""
        async with get_sessionmaker()() as session:
            result = await session.execute(
                update(JobRow)
                .where(
                    JobRow.status.in_([JobStatus.DONE.value, JobStatus.FAILED.value]),
                    JobRow.completed_at < older_than,
                )
                .values(messages=[], state=None)
            )
            await session.commit()
            count = result.rowcount or 0
        if count:
            _log.info("job_blobs_trimmed", count=count, older_than=older_than.isoformat())
        return count


# Singleton instance
job_store = JobStore()
