"""In-memory job store for tracking analysis jobs and their results.

In production, this would be backed by PostgreSQL.
For now, provides a simple async-safe store for the MVP.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

import structlog

from app.models import JobStatus
from app.models.agent import AgentMessage
from app.models.report import GapReport

if TYPE_CHECKING:  # pragma: no cover
    from app.services.orchestrator import ComplianceState


_log = structlog.get_logger()

DEFAULT_MAX_JOBS = 100


def _utcnow() -> datetime:
    """Timezone-aware UTC now (replaces deprecated datetime.utcnow())."""
    return datetime.now(timezone.utc)


# Used as the sort-fallback for jobs missing completed_at; must be tz-aware
# so it stays comparable to _utcnow() values.
_DATETIME_MAX_UTC = datetime.max.replace(tzinfo=timezone.utc)


@dataclass
class Job:
    """A single compliance analysis job."""

    job_id: str
    filename: str
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = field(default_factory=_utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    report: Optional[GapReport] = None
    # locale → machine-translated copy of `report`, cached for the job's in-memory
    # lifetime. Re-translated after eviction/restart (it is a cache, not persistence).
    report_translations: dict[str, GapReport] = field(default_factory=dict)
    messages: list[AgentMessage] = field(default_factory=list)
    # D11: single field holding the LangGraph ComplianceState TypedDict (partial
    # until pipeline completes). Avoids duplicating ~6 fields on Job.
    state: Optional["ComplianceState"] = None


class JobStore:
    """Async-safe in-memory job store with LRU eviction of completed jobs."""

    def __init__(self, max_jobs: int = DEFAULT_MAX_JOBS):
        self._jobs: dict[str, Job] = {}
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()
        self._max_jobs = max_jobs

    async def create_job(self, job_id: str, filename: str) -> Job:
        async with self._lock:
            job = Job(job_id=job_id, filename=filename)
            self._jobs[job_id] = job
            self._evict_if_needed_locked()
            return job

    async def get_job(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    async def list_all(self) -> list[Job]:
        # Shallow-copy each Job under the lock so callers observe a consistent
        # snapshot of status/report/error/completed_at even if orchestrator
        # coroutines mutate the originals after we return.
        async with self._lock:
            return [replace(job) for job in self._jobs.values()]

    async def update_status(self, job_id: str, status: JobStatus):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = status
                if status == JobStatus.DONE:
                    self._jobs[job_id].completed_at = _utcnow()

    async def set_report(self, job_id: str, report: GapReport):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].report = report

    async def get_translation(self, job_id: str, locale: str) -> Optional[GapReport]:
        """Return the cached translated copy for (job, locale), or None on miss."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return job.report_translations.get(locale)

    async def set_translation(self, job_id: str, locale: str, report: GapReport):
        """Cache a translated copy of the report for (job, locale)."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.report_translations[locale] = report

    async def set_error(self, job_id: str, error: str):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = JobStatus.FAILED
                self._jobs[job_id].error = error
                # Treat FAILED as terminal for LRU eviction purposes.
                if self._jobs[job_id].completed_at is None:
                    self._jobs[job_id].completed_at = _utcnow()

    async def add_message(self, job_id: str, message: AgentMessage):
        """Add a message and notify all subscribers."""
        async with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.messages.append(message)
            # Snapshot subscriber queues under the lock so eviction can't mutate
            # the list while we iterate.
            queues = list(self._queues.get(job_id, []))
        for queue in queues:
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass

    async def set_state(self, job_id: str, state: "ComplianceState"):
        """Overwrite the entire ComplianceState snapshot for a job."""
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].state = dict(state)  # shallow copy

    async def merge_state(self, job_id: str, partial: dict[str, Any]):
        """Merge a partial ComplianceState dict into the existing state.

        LangGraph reducers (e.g. `operator.add` on messages) have already
        produced the per-node delta, so a shallow `dict.update` is correct:
        each agent overwrites the keys it owns.
        """
        async with self._lock:
            if job_id not in self._jobs:
                return
            job = self._jobs[job_id]
            if job.state is None:
                job.state = dict(partial)
            else:
                merged = dict(job.state)
                merged.update(partial)
                job.state = merged

    async def subscribe(self, job_id: str) -> Optional[asyncio.Queue]:
        """Subscribe to real-time messages for a job. Returns a Queue."""
        if job_id not in self._jobs:
            return None
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._queues.setdefault(job_id, []).append(queue)
        return queue

    async def unsubscribe(self, job_id: str, queue: asyncio.Queue):
        """Remove a subscriber queue."""
        if job_id in self._queues:
            try:
                self._queues[job_id].remove(queue)
            except ValueError:
                pass

    # --- Internal -----------------------------------------------------------

    def _evict_if_needed_locked(self):
        """Evict oldest DONE/FAILED jobs to stay within max_jobs.

        Caller must hold self._lock. RUNNING/QUEUED/PROCESSING jobs are
        immune — if every job in the store is active and we're over capacity,
        we let it grow and emit a warning rather than block job creation.
        """
        if len(self._jobs) <= self._max_jobs:
            return
        evictable = [
            (jid, j)
            for jid, j in self._jobs.items()
            if j.status in (JobStatus.DONE, JobStatus.FAILED)
        ]
        if not evictable:
            _log.warning(
                "job_store_over_capacity_no_evictable",
                size=len(self._jobs),
                max_jobs=self._max_jobs,
            )
            return
        evictable.sort(key=lambda kv: kv[1].completed_at or _DATETIME_MAX_UTC)
        to_evict = len(self._jobs) - self._max_jobs
        for jid, _ in evictable[:to_evict]:
            del self._jobs[jid]
            self._queues.pop(jid, None)


# Singleton instance
job_store = JobStore()
