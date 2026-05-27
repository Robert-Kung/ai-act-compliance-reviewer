"""Unit tests for job_store.py — subscriber queue isolation + state/LRU."""

import asyncio
from datetime import datetime, timedelta, timezone


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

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


class TestListAll:
    @pytest.mark.asyncio
    async def test_empty_store_returns_empty_list(self, store):
        assert await store.list_all() == []

    @pytest.mark.asyncio
    async def test_returns_all_mixed_status_jobs(self, store):
        await store.create_job("q", "a.md")
        await store.create_job("p", "b.md")
        await store.update_status("p", JobStatus.PROCESSING)
        await store.create_job("d", "c.md")
        await store.update_status("d", JobStatus.DONE)
        await store.create_job("f", "e.md")
        await store.set_error("f", "boom")

        jobs = await store.list_all()
        assert {j.job_id for j in jobs} == {"q", "p", "d", "f"}

    @pytest.mark.asyncio
    async def test_snapshot_immune_to_post_snapshot_mutation(self, store):
        """list_all returns shallow copies — later set_report/update_status on
        the live job must not mutate fields already captured in the snapshot."""
        from app.models.report import GapReport, ReportSummary

        await store.create_job("j1", "f.pdf")
        await store.update_status("j1", JobStatus.PROCESSING)

        snapshot = await store.list_all()
        captured = snapshot[0]
        assert captured.status == JobStatus.PROCESSING
        assert captured.report is None

        # Live mutation after snapshot.
        report = GapReport(job_id="j1", summary=ReportSummary(total_gaps=0))
        await store.set_report("j1", report)
        await store.update_status("j1", JobStatus.DONE)

        # Snapshot must remain pinned to the pre-mutation values.
        assert captured.status == JobStatus.PROCESSING
        assert captured.report is None

    @pytest.mark.asyncio
    async def test_concurrent_create_and_list_is_safe(self, store):
        async def creator():
            for i in range(50):
                await store.create_job(f"c{i}", "f")

        async def lister():
            results = []
            for _ in range(50):
                results.append(await store.list_all())
                await asyncio.sleep(0)
            return results

        creator_task = asyncio.create_task(creator())
        lister_task = asyncio.create_task(lister())
        snapshots = await lister_task
        await creator_task

        # No exception, and each snapshot is a consistent list (no half-mutated entries).
        for snap in snapshots:
            assert all(isinstance(j, Job) for j in snap)


class TestJobState:
    """D11 — Job.state holds the ComplianceState TypedDict."""

    @pytest.mark.asyncio
    async def test_state_field_defaults_none(self):
        job = Job(job_id="j", filename="f")
        assert job.state is None

    @pytest.mark.asyncio
    async def test_set_state_overwrites_existing(self):
        store = JobStore()
        await store.create_job("job_1", "test.md")
        await store.set_state("job_1", {"system_features": [{"name": "A"}]})
        await store.set_state("job_1", {"system_features": [{"name": "B"}]})
        job = await store.get_job("job_1")
        assert job.state == {"system_features": [{"name": "B"}]}

    @pytest.mark.asyncio
    async def test_merge_state_initializes_when_none(self):
        store = JobStore()
        await store.create_job("job_1", "test.md")
        await store.merge_state("job_1", {"intended_purpose": "demo"})
        job = await store.get_job("job_1")
        assert job.state == {"intended_purpose": "demo"}

    @pytest.mark.asyncio
    async def test_merge_state_overlays_partial(self):
        store = JobStore()
        await store.create_job("job_1", "test.md")
        await store.set_state(
            "job_1",
            {"system_features": [{"name": "A"}], "intended_purpose": "v1"},
        )
        await store.merge_state("job_1", {"intended_purpose": "v2"})
        job = await store.get_job("job_1")
        assert job.state["system_features"] == [{"name": "A"}]
        assert job.state["intended_purpose"] == "v2"

    @pytest.mark.asyncio
    async def test_merge_state_on_missing_job_is_noop(self):
        store = JobStore()
        # Should not raise.
        await store.merge_state("ghost", {"x": 1})
        assert await store.get_job("ghost") is None


class TestLRUEviction:
    """LRU eviction: only DONE/FAILED are evictable; RUNNING jobs are immune."""

    @pytest.mark.asyncio
    async def test_within_capacity_does_not_evict(self):
        store = JobStore(max_jobs=3)
        for i in range(3):
            await store.create_job(f"j{i}", "f")
        assert len(store._jobs) == 3

    @pytest.mark.asyncio
    async def test_evicts_oldest_completed_when_over_capacity(self):
        store = JobStore(max_jobs=2)
        # Two completed jobs with explicit completed_at timestamps.
        await store.create_job("old", "f")
        await store.update_status("old", JobStatus.DONE)
        await store.create_job("new", "f")
        await store.update_status("new", JobStatus.DONE)
        # Force ordering: make "old" older than "new".
        store._jobs["old"].completed_at = _utcnow() - timedelta(hours=1)
        store._jobs["new"].completed_at = _utcnow()
        # Third job should trigger eviction of "old".
        await store.create_job("third", "f")
        assert "old" not in store._jobs
        assert "new" in store._jobs
        assert "third" in store._jobs

    @pytest.mark.asyncio
    async def test_lru_never_evicts_running(self):
        """Regression: RUNNING/PROCESSING/QUEUED must never be evicted."""
        store = JobStore(max_jobs=2)
        await store.create_job("active1", "f")
        await store.update_status("active1", JobStatus.PROCESSING)
        await store.create_job("active2", "f")
        await store.update_status("active2", JobStatus.PROCESSING)
        # No DONE/FAILED jobs exist; adding a third must not evict actives.
        await store.create_job("active3", "f")
        assert {"active1", "active2", "active3"}.issubset(store._jobs.keys())
        assert len(store._jobs) == 3  # over capacity, but actives preserved

    @pytest.mark.asyncio
    async def test_evicts_failed_in_addition_to_done(self):
        store = JobStore(max_jobs=2)
        await store.create_job("failed", "f")
        await store.set_error("failed", "boom")
        await store.create_job("done", "f")
        await store.update_status("done", JobStatus.DONE)
        store._jobs["failed"].completed_at = _utcnow() - timedelta(hours=1)
        store._jobs["done"].completed_at = _utcnow()
        await store.create_job("third", "f")
        # Oldest terminal job (failed) should be evicted.
        assert "failed" not in store._jobs

    @pytest.mark.asyncio
    async def test_eviction_drops_subscriber_queues(self):
        store = JobStore(max_jobs=1)
        await store.create_job("old", "f")
        q = await store.subscribe("old")
        assert q is not None
        await store.update_status("old", JobStatus.DONE)
        store._jobs["old"].completed_at = _utcnow() - timedelta(hours=1)
        await store.create_job("new", "f")
        assert "old" not in store._jobs
        assert "old" not in store._queues
