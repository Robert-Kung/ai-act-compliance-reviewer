"""Integration tests for GET /api/v1/reports/{job_id} with ?lang= (i18n)."""

import pytest

from app.models import JobStatus
from app.models.report import ComplianceGap, GapReport, ReportSummary
from app.services.job_store import job_store


@pytest.fixture(autouse=True)
def _isolate_job_store():
    job_store._queues.clear()
    yield
    job_store._queues.clear()


def _en_report(job_id: str) -> GapReport:
    return GapReport(
        job_id=job_id,
        language="en",
        summary=ReportSummary(high_risk=1, total_gaps=1),
        gaps=[ComplianceGap(id="gap-01", severity="high", title="EN title",
                            description="d", suggestion="s")],
        executive_summary="English summary.",
    )


async def _seed_done_job(job_id: str, report: GapReport):
    await job_store.create_job(job_id, "spec.md")
    await job_store.set_report(job_id, report)
    await job_store.update_status(job_id, JobStatus.DONE)


@pytest.mark.asyncio
async def test_original_passthrough_no_lang(async_client):
    await _seed_done_job("j1", _en_report("j1"))
    res = await async_client.get("/api/v1/reports/j1")
    assert res.status_code == 200
    body = res.json()
    assert body["gaps"][0]["title"] == "EN title"
    assert body["machine_translated"] is False


@pytest.mark.asyncio
async def test_matching_locale_returns_original(async_client):
    await _seed_done_job("j2", _en_report("j2"))
    res = await async_client.get("/api/v1/reports/j2?lang=en")
    assert res.status_code == 200
    assert res.json()["machine_translated"] is False


@pytest.mark.asyncio
async def test_invalid_lang_returns_422(async_client):
    await _seed_done_job("j3", _en_report("j3"))
    res = await async_client.get("/api/v1/reports/j3?lang=fr")
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_still_processing_returns_202(async_client):
    await job_store.create_job("j4", "spec.md")
    await job_store.update_status("j4", JobStatus.PROCESSING)
    res = await async_client.get("/api/v1/reports/j4?lang=zh-Hant")
    assert res.status_code == 202


@pytest.mark.asyncio
async def test_failed_returns_500(async_client):
    await job_store.create_job("j5", "spec.md")
    await job_store.set_error("j5", "pipeline blew up")
    res = await async_client.get("/api/v1/reports/j5")
    assert res.status_code == 500


@pytest.mark.asyncio
async def test_unreadable_report_returns_500_not_202(async_client):
    """D7: a DONE job whose stored report is corrupt must surface a format error,
    never look 'still processing' (202) forever."""
    from sqlalchemy import update

    import app.db.session as db_session
    from app.db.models import JobRow

    await job_store.create_job("j6", "spec.md")
    await job_store.update_status("j6", JobStatus.DONE)
    async with db_session.get_sessionmaker()() as session:
        await session.execute(
            update(JobRow).where(JobRow.job_id == "j6").values(report={"not": "a report"})
        )
        await session.commit()
    res = await async_client.get("/api/v1/reports/j6")
    assert res.status_code == 500
    assert "format error" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_cache_miss_translates_then_hit_uses_cache(async_client, monkeypatch):
    await _seed_done_job("j6", _en_report("j6"))

    calls = {"n": 0}

    async def fake_translate(report, target):
        calls["n"] += 1
        return report.model_copy(update={
            "gaps": [g.model_copy(update={"title": "ZH 標題"}) for g in report.gaps],
            "language": target,
            "machine_translated": True,
            "source_language": report.language,
        })

    monkeypatch.setattr("app.routers.reports.translate_report", fake_translate)

    # Miss → translate
    r1 = await async_client.get("/api/v1/reports/j6?lang=zh-Hant")
    assert r1.status_code == 200
    assert r1.json()["gaps"][0]["title"] == "ZH 標題"
    assert r1.json()["machine_translated"] is True
    assert calls["n"] == 1

    # Hit → cached copy, no second translation
    r2 = await async_client.get("/api/v1/reports/j6?lang=zh-Hant")
    assert r2.status_code == 200
    assert r2.json()["gaps"][0]["title"] == "ZH 標題"
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_translation_failure_not_cached(async_client, monkeypatch):
    await _seed_done_job("j7", _en_report("j7"))

    calls = {"n": 0}

    async def failing_translate(report, target):
        calls["n"] += 1
        return report  # failure path: original, machine_translated stays False

    monkeypatch.setattr("app.routers.reports.translate_report", failing_translate)

    r1 = await async_client.get("/api/v1/reports/j7?lang=zh-Hant")
    assert r1.status_code == 200
    assert r1.json()["machine_translated"] is False

    # Not cached → second request retries translation
    r2 = await async_client.get("/api/v1/reports/j7?lang=zh-Hant")
    assert r2.status_code == 200
    assert calls["n"] == 2
