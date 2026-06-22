"""Unit tests for the PostgreSQL-backed job_store.

Covers durability across restart, the get_job snapshot contract, JSONB
round-trip fidelity, reconciliation of interrupted jobs, append-only
retention, the report-reload guard, and in-process pub/sub + translations.
Runs against the Postgres test DB provisioned in conftest.
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.models import JobRow
import app.db.session as db_session
from app.models import JobStatus
from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.models.report import ComplianceGap, GapReport, LegalReference, ReportSummary
from app.services.job_store import Job, JobStore


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _msg(text_: str = "test") -> AgentMessage:
    return AgentMessage(agent=AgentName.SYSTEM_ANALYZER, status=AgentStatus.DONE, message=text_)


def _report(job_id: str = "job_1", gaps: int = 1) -> GapReport:
    return GapReport(
        job_id=job_id,
        summary=ReportSummary(total_gaps=gaps, high_risk=gaps),
        gaps=[
            ComplianceGap(
                id=f"g{i}",
                severity="high",
                title=f"Gap {i}",
                description="d",
                suggestion="s",
                references=[LegalReference(node_id="art-50-1", text="…")],
            )
            for i in range(gaps)
        ],
        language="zh-Hant",
    )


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
        # DB-backed: get_job returns a detached snapshot, not the same object.
        assert fetched is not job
        assert fetched.job_id == "job_1"
        assert fetched.filename == "test.md"

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, store):
        assert await store.get_job("nonexistent") is None

    @pytest.mark.asyncio
    async def test_list_all_ordered_by_created_at(self, store):
        for jid in ("a", "b", "c"):
            await store.create_job(jid, "f")
        assert [j.job_id for j in await store.list_all()] == ["a", "b", "c"]

    @pytest.mark.asyncio
    async def test_list_all_omits_heavy_blobs_keeps_report(self, store):
        await store.create_job("j", "f")
        await store.add_message("j", _msg("m"))
        await store.merge_state("j", {"intended_purpose": "p"})
        await store.set_report_and_complete("j", _report("j", gaps=2))
        listed = (await store.list_all())[0]
        # Heavy blobs are not hydrated in the list view…
        assert listed.messages == []
        assert listed.state is None
        # …but report (for gap_count/language) is.
        assert listed.report is not None and len(listed.report.gaps) == 2
        # get_job still returns the full object.
        full = await store.get_job("j")
        assert full.messages and full.state is not None

    @pytest.mark.asyncio
    async def test_update_status_stamps_completed_at(self, store):
        await store.create_job("job_1", "test.md")
        await store.update_status("job_1", JobStatus.DONE)
        job = await store.get_job("job_1")
        assert job.status == JobStatus.DONE
        assert job.completed_at is not None

    @pytest.mark.asyncio
    async def test_set_error(self, store):
        await store.create_job("job_1", "test.md")
        await store.set_error("job_1", "something broke")
        job = await store.get_job("job_1")
        assert job.status == JobStatus.FAILED
        assert job.error == "something broke"
        assert job.completed_at is not None

    @pytest.mark.asyncio
    async def test_job_dataclass_has_no_subscribers_field(self):
        job = Job(job_id="j", filename="f")
        assert not hasattr(job, "subscribers")


class TestSnapshotContract:
    """F2: get_job returns a detached snapshot; mutate-then-observe needs re-fetch."""

    @pytest.mark.asyncio
    async def test_returned_job_does_not_write_through(self, store):
        await store.create_job("j1", "f.pdf")
        snap = await store.get_job("j1")
        snap.status = JobStatus.DONE  # mutate the snapshot
        refetch = await store.get_job("j1")
        assert refetch.status == JobStatus.QUEUED  # not written through

    @pytest.mark.asyncio
    async def test_refetch_reflects_writes(self, store):
        await store.create_job("j1", "f.pdf")
        await store.update_status("j1", JobStatus.PROCESSING)
        await store.set_report("j1", _report("j1"))
        await store.update_status("j1", JobStatus.DONE)
        job = await store.get_job("j1")
        assert job.status == JobStatus.DONE
        assert job.report is not None and len(job.report.gaps) == 1

    @pytest.mark.asyncio
    async def test_list_all_snapshot_immune_to_later_mutation(self, store):
        await store.create_job("j1", "f.pdf")
        await store.update_status("j1", JobStatus.PROCESSING)
        captured = (await store.list_all())[0]
        assert captured.status == JobStatus.PROCESSING and captured.report is None
        await store.set_report("j1", _report("j1"))
        await store.update_status("j1", JobStatus.DONE)
        assert captured.status == JobStatus.PROCESSING and captured.report is None


class TestRestartSurvival:
    """5.2: data survives a 'restart' — a fresh store instance reads persisted rows."""

    @pytest.mark.asyncio
    async def test_job_report_messages_state_survive(self, store):
        await store.create_job("j1", "f.pdf")
        await store.add_message("j1", _msg("hello"))
        await store.merge_state("j1", {"intended_purpose": "demo"})
        await store.set_report("j1", _report("j1", gaps=2))
        await store.update_status("j1", JobStatus.DONE)

        fresh = JobStore()  # simulate process restart: empty in-process caches
        job = await fresh.get_job("j1")
        assert job.status == JobStatus.DONE
        assert [m.message for m in job.messages] == ["hello"]
        assert job.state["intended_purpose"] == "demo"
        assert len(job.report.gaps) == 2
        assert job.report.language == "zh-Hant"


class TestRoundTripFidelity:
    """5.5: tz-aware datetimes, enums, nested GapReport survive JSONB round-trip."""

    @pytest.mark.asyncio
    async def test_message_tz_and_enum_roundtrip(self, store):
        await store.create_job("j1", "f.pdf")
        msg = _msg("m1")
        await store.add_message("j1", msg)
        job = await store.get_job("j1")
        got = job.messages[0]
        assert got.agent == AgentName.SYSTEM_ANALYZER  # enum round-trips
        assert got.status == AgentStatus.DONE
        assert got.timestamp.tzinfo is not None  # tz-aware preserved
        assert abs((got.timestamp - msg.timestamp).total_seconds()) < 1

    @pytest.mark.asyncio
    async def test_nested_report_in_state_roundtrips(self, store):
        await store.create_job("j1", "f.pdf")
        await store.merge_state("j1", {"final_report": _report("j1"), "iteration_count": 2})
        job = await store.get_job("j1")
        # state stays JSON dicts; pydantic coerces at the debug boundary.
        assert job.state["iteration_count"] == 2
        assert job.state["final_report"]["gaps"][0]["severity"] == "high"


class TestMergeState:
    @pytest.mark.asyncio
    async def test_initializes_when_none(self, store):
        await store.create_job("j", "f")
        await store.merge_state("j", {"intended_purpose": "demo"})
        assert (await store.get_job("j")).state == {"intended_purpose": "demo"}

    @pytest.mark.asyncio
    async def test_overlays_partial(self, store):
        await store.create_job("j", "f")
        await store.set_state("j", {"system_features": [{"name": "A"}], "intended_purpose": "v1"})
        await store.merge_state("j", {"intended_purpose": "v2"})
        state = (await store.get_job("j")).state
        assert state["system_features"] == [{"name": "A"}]
        assert state["intended_purpose"] == "v2"

    @pytest.mark.asyncio
    async def test_noop_on_missing_job(self, store):
        await store.merge_state("ghost", {"x": 1})
        assert await store.get_job("ghost") is None

    @pytest.mark.asyncio
    async def test_concurrent_merge_no_lost_update(self, store):
        """Row-lock (FOR UPDATE) must prevent one delta clobbering the other."""
        await store.create_job("j", "f")
        await asyncio.gather(
            store.merge_state("j", {"a": 1}),
            store.merge_state("j", {"b": 2}),
        )
        assert (await store.get_job("j")).state == {"a": 1, "b": 2}

    @pytest.mark.asyncio
    async def test_document_text_preserved_across_later_merge(self, store):
        await store.create_job("j", "f")
        await store.merge_state("j", {"document_text": "DOC", "intended_purpose": "p"})
        await store.merge_state("j", {"iteration_count": 1})  # no document_text
        assert (await store.get_job("j")).state["document_text"] == "DOC"

    @pytest.mark.asyncio
    async def test_document_text_excluded_from_state_blob(self, store):
        await store.create_job("j", "f")
        await store.merge_state("j", {"document_text": "X" * 5000, "intended_purpose": "p"})
        # Persisted state blob must NOT carry document_text (stored in its own column).
        engine = create_async_engine(db_session.get_engine().url)
        async with engine.connect() as conn:
            raw_state = await conn.scalar(text("SELECT state FROM jobs WHERE job_id='j'"))
            doc_col = await conn.scalar(text("SELECT document_text FROM jobs WHERE job_id='j'"))
        await engine.dispose()
        assert "document_text" not in raw_state
        assert doc_col == "X" * 5000
        # …but it is re-injected on hydration.
        assert (await store.get_job("j")).state["document_text"] == "X" * 5000


class TestPubSub:
    @pytest.mark.asyncio
    async def test_add_message_persists_and_fans_out(self, store):
        await store.create_job("j", "f")
        queue = await store.subscribe("j")
        assert queue is not None
        await store.add_message("j", _msg("live"))
        received = queue.get_nowait()
        assert received.message == "live"
        # Also persisted:
        assert [m.message for m in (await store.get_job("j")).messages] == ["live"]

    @pytest.mark.asyncio
    async def test_subscribe_nonexistent_returns_none(self, store):
        assert await store.subscribe("no_such_job") is None

    @pytest.mark.asyncio
    async def test_unsubscribe_stops_delivery(self, store):
        await store.create_job("j", "f")
        queue = await store.subscribe("j")
        await store.unsubscribe("j", queue)
        await store.add_message("j", _msg("after"))
        assert queue.empty()


class TestReconciliation:
    """5.3: QUEUED/PROCESSING → FAILED on startup; DONE/FAILED untouched."""

    @pytest.mark.asyncio
    async def test_reconcile_interrupted(self, store):
        await store.create_job("q", "f")  # QUEUED
        await store.create_job("p", "f")
        await store.update_status("p", JobStatus.PROCESSING)
        await store.create_job("d", "f")
        await store.update_status("d", JobStatus.DONE)
        await store.create_job("e", "f")
        await store.set_error("e", "real failure")

        count = await store.reconcile_interrupted()
        assert count == 2
        assert (await store.get_job("q")).status == JobStatus.FAILED
        assert (await store.get_job("q")).error == "interrupted by restart"
        assert (await store.get_job("p")).status == JobStatus.FAILED
        assert (await store.get_job("d")).status == JobStatus.DONE
        assert (await store.get_job("e")).status == JobStatus.FAILED
        assert (await store.get_job("e")).error == "real failure"  # untouched


class TestRetention:
    """5.10: append-only — reports retained well beyond the old limit of 100."""

    @pytest.mark.asyncio
    async def test_reports_retained_beyond_100(self, store):
        for i in range(150):
            await store.create_job(f"j{i}", "f")
            await store.update_status(f"j{i}", JobStatus.DONE)
        assert len(await store.list_all()) == 150

    @pytest.mark.asyncio
    async def test_trim_blobs_spares_active_and_keeps_reports(self, store):
        await store.create_job("old_done", "f")
        await store.set_report("old_done", _report("old_done"))
        await store.update_status("old_done", JobStatus.DONE)
        await store.create_job("active", "f")
        await store.update_status("active", JobStatus.PROCESSING)
        await store.add_message("active", _msg("running"))
        # Force old_done's completed_at into the past.
        async with db_session.get_sessionmaker()() as session:
            await session.execute(
                update(JobRow).where(JobRow.job_id == "old_done").values(
                    completed_at=_utcnow() - timedelta(days=40)
                )
            )
            await session.commit()

        trimmed = await store.trim_blobs(_utcnow() - timedelta(days=30))
        assert trimmed == 1
        old = await store.get_job("old_done")
        assert old.report is not None  # report retained
        assert old.messages == []  # blob trimmed
        active = await store.get_job("active")
        assert active.messages and active.messages[0].message == "running"  # active spared


class TestReportReloadGuard:
    """5.9 / D7: a corrupt stored report does NOT surface as zero findings."""

    @pytest.mark.asyncio
    async def test_corrupt_report_marked_unreadable(self, store):
        await store.create_job("j", "f")
        await store.update_status("j", JobStatus.DONE)
        # Write malformed report JSONB directly (missing required fields).
        async with db_session.get_sessionmaker()() as session:
            await session.execute(
                update(JobRow).where(JobRow.job_id == "j").values(report={"not": "a report"})
            )
            await session.commit()
        job = await store.get_job("j")
        assert job.report is None  # not coerced to an empty report
        assert job.report_unreadable is True


class TestTranslationCache:
    """5.11: translations are in-process only; empty after restart, regenerable."""

    @pytest.mark.asyncio
    async def test_translation_cached_in_process(self, store):
        await store.create_job("j", "f")
        await store.set_report("j", _report("j"))
        translated = _report("j")
        translated.machine_translated = True
        await store.set_translation("j", "en", translated)
        assert (await store.get_translation("j", "en")) is not None
        assert (await store.get_job("j")).report_translations.get("en") is not None

    @pytest.mark.asyncio
    async def test_translations_empty_after_restart(self, store):
        await store.create_job("j", "f")
        await store.set_report("j", _report("j"))
        t = _report("j")
        t.machine_translated = True
        await store.set_translation("j", "en", t)
        fresh = JobStore()  # simulate restart
        assert await fresh.get_translation("j", "en") is None
        assert (await fresh.get_job("j")).report_translations == {}


class TestDbDown:
    """5.13: a DB-unreachable condition surfaces as an error (lifespan hard-fails)."""

    @pytest.mark.asyncio
    async def test_reconcile_raises_when_db_unreachable(self, store):
        bad = create_async_engine("postgresql+asyncpg://guardian:guardian@localhost:1/nope")
        db_session._engine = bad
        db_session._sessionmaker = None
        with pytest.raises(Exception):
            await store.reconcile_interrupted()
        # conftest._clean_db teardown resets the engine for the next test.


class TestConcurrency:
    @pytest.mark.asyncio
    async def test_concurrent_create_and_list_is_safe(self, store):
        async def creator():
            for i in range(20):
                await store.create_job(f"c{i}", "f")

        async def lister():
            out = []
            for _ in range(20):
                out.append(await store.list_all())
                await asyncio.sleep(0)
            return out

        creator_task = asyncio.create_task(creator())
        snapshots = await lister()
        await creator_task
        for snap in snapshots:
            assert all(isinstance(j, Job) for j in snap)
            # No half-written / duplicate rows in any snapshot.
            ids = [j.job_id for j in snap]
            assert len(ids) == len(set(ids))
        # All 20 creates landed and are listable.
        assert len(await store.list_all()) == 20
