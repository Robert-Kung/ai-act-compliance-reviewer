"""Report Synthesizer Agent — generates the final structured compliance report."""

from datetime import datetime

from app.models.report import ComplianceGap, GapReport, ReportSummary


async def run_synthesizer(job_id: str, gaps: list[ComplianceGap]) -> GapReport:
    """
    Generate the final structured compliance report.

    Args:
        job_id: The analysis job identifier.
        gaps: All compliance gaps identified by the auditor.

    Returns:
        Complete GapReport with summary statistics and gap details.
    """
    # Compute summary
    high = sum(1 for g in gaps if g.severity == "high")
    medium = sum(1 for g in gaps if g.severity == "medium")
    low = sum(1 for g in gaps if g.severity == "low")

    summary = ReportSummary(
        high_risk=high,
        medium_risk=medium,
        low_risk=low,
        total_gaps=len(gaps),
    )

    return GapReport(
        job_id=job_id,
        summary=summary,
        gaps=gaps,
        generated_at=datetime.utcnow().isoformat(),
    )
