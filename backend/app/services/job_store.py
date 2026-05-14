"""In-memory job store for tracking analysis jobs and their results.

In production, this would be backed by PostgreSQL.
For now, provides a simple async-safe store for the MVP.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.models import JobStatus
from app.models.agent import AgentMessage
from app.models.report import GapReport


@dataclass
class Job:
    """A single compliance analysis job."""

    job_id: str
    filename: str
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    report: Optional[GapReport] = None
    messages: list[AgentMessage] = field(default_factory=list)
    # Subscribers: asyncio.Queues for WebSocket connections
    subscribers: list[asyncio.Queue] = field(default_factory=list)


class JobStore:
    """Thread-safe in-memory job store."""

    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = asyncio.Lock()

    async def create_job(self, job_id: str, filename: str) -> Job:
        async with self._lock:
            job = Job(job_id=job_id, filename=filename)
            self._jobs[job_id] = job
            return job

    async def get_job(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    async def update_status(self, job_id: str, status: JobStatus):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = status
                if status == JobStatus.DONE:
                    self._jobs[job_id].completed_at = datetime.utcnow()

    async def set_report(self, job_id: str, report: GapReport):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].report = report

    async def set_error(self, job_id: str, error: str):
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].status = JobStatus.FAILED
                self._jobs[job_id].error = error

    async def add_message(self, job_id: str, message: AgentMessage):
        """Add a message and notify all subscribers."""
        if job_id in self._jobs:
            self._jobs[job_id].messages.append(message)
            # Push to all WebSocket subscribers
            for queue in self._jobs[job_id].subscribers:
                try:
                    queue.put_nowait(message)
                except asyncio.QueueFull:
                    pass  # Drop if subscriber is slow

    async def subscribe(self, job_id: str) -> Optional[asyncio.Queue]:
        """Subscribe to real-time messages for a job. Returns a Queue."""
        if job_id not in self._jobs:
            return None
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._jobs[job_id].subscribers.append(queue)
        return queue

    async def unsubscribe(self, job_id: str, queue: asyncio.Queue):
        """Remove a subscriber queue."""
        if job_id in self._jobs:
            try:
                self._jobs[job_id].subscribers.remove(queue)
            except ValueError:
                pass


# Singleton instance
job_store = JobStore()
