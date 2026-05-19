"""Unit tests for job_store.py — subscriber queue isolation."""

import asyncio

import pytest

from app.models import JobStatus
from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.services.job_store import Job, JobStore


@pytest.fixture
def store():
    return JobStore()


class TestJobStore:
    @pytest.mark.asyncio
    async def test_create_and_get_job(self, store):
        job = await store.create_job("job_1", "test.md")
        assert job.job_id == "job_1"
        assert job.status == JobStatus.QUEUED
        fetched = await store.get_job("job_1")
        assert fetched is job

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, store):
        assert await store.get_job("nonexistent") is None

    @pytest.mark.asyncio
    async def test_update_status(self, store):
        await store.create_job("job_1", "test.md")
        await store.update_status("job_1", JobStatus.DONE)
        job = await store.get_job("job_1")
        assert job.status == JobStatus.DONE
        assert job.completed_at is not None

    @pytest.mark.asyncio
    async def test_subscribe_receives_messages(self, store):
        await store.create_job("job_1", "test.md")
        queue = await store.subscribe("job_1")
        assert queue is not None

        msg = AgentMessage(
            agent=AgentName.SYSTEM_ANALYZER,
            status=AgentStatus.DONE,
            message="test",
        )
        await store.add_message("job_1", msg)

        received = queue.get_nowait()
        assert received.message == "test"

    @pytest.mark.asyncio
    async def test_subscribe_nonexistent_returns_none(self, store):
        assert await store.subscribe("no_such_job") is None

    @pytest.mark.asyncio
    async def test_unsubscribe_stops_delivery(self, store):
        await store.create_job("job_1", "test.md")
        queue = await store.subscribe("job_1")
        await store.unsubscribe("job_1", queue)

        msg = AgentMessage(
            agent=AgentName.SYSTEM_ANALYZER,
            status=AgentStatus.DONE,
            message="after unsub",
        )
        await store.add_message("job_1", msg)
        assert queue.empty()

    @pytest.mark.asyncio
    async def test_job_dataclass_has_no_subscribers_field(self):
        """Ensure asyncio.Queue is NOT on the Job dataclass."""
        job = Job(job_id="j", filename="f")
        assert not hasattr(job, "subscribers")

    @pytest.mark.asyncio
    async def test_set_error(self, store):
        await store.create_job("job_1", "test.md")
        await store.set_error("job_1", "something broke")
        job = await store.get_job("job_1")
        assert job.status == JobStatus.FAILED
        assert job.error == "something broke"
