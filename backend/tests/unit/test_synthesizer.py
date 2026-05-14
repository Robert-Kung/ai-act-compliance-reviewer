"""Unit tests for the Report Synthesizer Agent."""

import pytest

from app.models.report import ComplianceGap
from app.services.synthesizer import run_synthesizer


@pytest.mark.asyncio
async def test_synthesizer_empty_gaps():
    report = await run_synthesizer("job_test", [])
    assert report.summary.total_gaps == 0
    assert report.summary.high_risk == 0
    assert report.job_id == "job_test"


@pytest.mark.asyncio
async def test_synthesizer_counts_severity():
    gaps = [
        ComplianceGap(id="g1", severity="high", title="A", description="", suggestion=""),
        ComplianceGap(id="g2", severity="high", title="B", description="", suggestion=""),
        ComplianceGap(id="g3", severity="medium", title="C", description="", suggestion=""),
        ComplianceGap(id="g4", severity="low", title="D", description="", suggestion=""),
    ]
    report = await run_synthesizer("job_123", gaps)
    assert report.summary.high_risk == 2
    assert report.summary.medium_risk == 1
    assert report.summary.low_risk == 1
    assert report.summary.total_gaps == 4
    assert report.generated_at is not None
