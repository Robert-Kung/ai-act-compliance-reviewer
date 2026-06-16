"""Integration tests for GET /api/v1/jobs (jobs list endpoint)."""

import pytest

from app.models import JobStatus
from app.models.report import ComplianceGap, GapReport, ReportSummary
from app.services.job_store import job_store


@pytest.fixture(autouse=True)
def _isolate_job_store():
    job_store._jobs.clear()
    job_store._queues.clear()
    yield
    job_store._jobs.clear()
    job_store._queues.clear()


def _gap(idx: int) -> ComplianceGap:
    return ComplianceGap(
        id=f"g{idx}",
        severity="high",
        title=f"Gap {idx}",
        description="d",
        suggestion="s",
    )


@pytest.mark.asyncio
async def test_empty_store_returns_empty_list(async_client):
    response = await async_client.get("/api/v1/jobs")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_returns_all_statuses_with_correct_gap_count(async_client):
    # DONE with 3 gaps
    await job_store.create_job("done_job", "report.pdf")
    report = GapReport(
        job_id="done_job",
        summary=ReportSummary(total_gaps=3, high_risk=3),
        gaps=[_gap(i) for i in range(3)],
    )
    await job_store.set_report("done_job", report)
    await job_store.update_status("done_job", JobStatus.DONE)

    # FAILED
    await job_store.create_job("failed_job", "bad.pdf")
    await job_store.set_error("failed_job", "rate limit exceeded")

    # PROCESSING
    await job_store.create_job("running_job", "wip.pdf")
    await job_store.update_status("running_job", JobStatus.PROCESSING)

    # QUEUED
    await job_store.create_job("queued_job", "new.pdf")

    response = await async_client.get("/api/v1/jobs")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 4
    by_id = {row["job_id"]: row for row in body}

    assert by_id["done_job"]["status"] == "DONE"
    assert by_id["done_job"]["gap_count"] == 3
    assert by_id["done_job"]["completed_at"] is not None
    assert by_id["done_job"]["error"] is None

    assert by_id["failed_job"]["status"] == "FAILED"
    assert by_id["failed_job"]["gap_count"] is None
    assert by_id["failed_job"]["error"] == "rate limit exceeded"
    assert by_id["failed_job"]["completed_at"] is not None

    assert by_id["running_job"]["status"] == "PROCESSING"
    assert by_id["running_job"]["gap_count"] is None
    assert by_id["running_job"]["completed_at"] is None

    assert by_id["queued_job"]["status"] == "QUEUED"
    assert by_id["queued_job"]["gap_count"] is None


@pytest.mark.asyncio
async def test_heavy_fields_excluded_from_response(async_client):
    await job_store.create_job("done_job", "report.pdf")
    report = GapReport(
        job_id="done_job",
        summary=ReportSummary(total_gaps=1, high_risk=1),
        gaps=[_gap(0)],
    )
    await job_store.set_report("done_job", report)
    await job_store.update_status("done_job", JobStatus.DONE)

    response = await async_client.get("/api/v1/jobs")
    body = response.json()
    assert len(body) == 1
    row = body[0]
    assert "report" not in row
    assert "messages" not in row
    assert "state" not in row
    assert set(row.keys()) == {
        "job_id",
        "filename",
        "status",
        "created_at",
        "completed_at",
        "gap_count",
        "error",
        "language",
    }
    # language is populated from the report's generation locale on DONE jobs.
    assert row["language"] == "en"


@pytest.mark.asyncio
async def test_unknown_query_params_are_ignored(async_client):
    await job_store.create_job("j1", "a.pdf")
    plain = await async_client.get("/api/v1/jobs")
    with_params = await async_client.get("/api/v1/jobs?sort=foo&q=bar")
    assert plain.status_code == with_params.status_code == 200
    assert plain.json() == with_params.json()
