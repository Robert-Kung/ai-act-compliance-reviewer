"""Unit tests for Phase 5 synthesizer: gap sort, disclaimer, domain_breakdown."""

import pytest

from app.models.report import ComplianceGap
from app.services.synthesizer import _sort_gaps, _compute_domain_breakdown


def make_gap(gap_id, severity="medium", confidence=0.8, tier="confirmed", tags=None, emergent=False) -> ComplianceGap:
    return ComplianceGap(
        id=gap_id,
        severity=severity,
        title=f"Gap {gap_id}",
        description="desc",
        suggestion="fix",
        confidence=confidence,
        confidence_tier=tier,
        tags=tags or [],
        emergent_risk=emergent,
    )


class TestGapSort:
    def test_annex_iii_domain_first(self):
        g_general = make_gap("g1", tags=["general_purpose"])
        g_employment = make_gap("g2", tags=["employment"])
        result = _sort_gaps([g_general, g_employment])
        ids = [g.id for g in result]
        assert ids.index("g2") < ids.index("g1")

    def test_confirmed_before_potential_within_domain(self):
        g_potential = make_gap("g1", tier="potential", tags=["employment"])
        g_confirmed = make_gap("g2", tier="confirmed", tags=["employment"])
        result = _sort_gaps([g_potential, g_confirmed])
        ids = [g.id for g in result]
        assert ids.index("g2") < ids.index("g1")

    def test_sort_is_deterministic(self):
        gaps = [make_gap(f"g{i}", tags=["employment"]) for i in range(5)]
        r1 = _sort_gaps(gaps)
        r2 = _sort_gaps(gaps)
        assert [g.id for g in r1] == [g.id for g in r2]


class TestDomainBreakdown:
    def test_employment_domain_counted(self):
        gaps = [make_gap("g1", tags=["employment"]), make_gap("g2", tags=["employment"])]
        breakdown = _compute_domain_breakdown(gaps)
        assert breakdown["employment"] == 2

    def test_no_domain_tag_defaults_to_general_purpose(self):
        gap = make_gap("g1", tags=[])
        breakdown = _compute_domain_breakdown([gap])
        assert breakdown.get("general_purpose", 0) == 1

    def test_mixed_domains(self):
        gaps = [
            make_gap("g1", tags=["biometrics"]),
            make_gap("g2", tags=["employment"]),
            make_gap("g3", tags=["employment"]),
        ]
        breakdown = _compute_domain_breakdown(gaps)
        assert breakdown["biometrics"] == 1
        assert breakdown["employment"] == 2


class TestGapReportSchema:
    def test_disclaimer_present_in_model_default(self):
        from app.models.report import GapReport, ReportSummary
        report = GapReport(
            job_id="test-job",
            summary=ReportSummary(),
        )
        assert "informational purposes only" in report.disclaimer
        assert "legal advice" in report.disclaimer

    def test_emergent_risks_field_present(self):
        from app.models.report import GapReport, ReportSummary
        gap = make_gap("e1", emergent=True)
        report = GapReport(
            job_id="test-job",
            summary=ReportSummary(),
            emergent_risks=[gap],
        )
        assert len(report.emergent_risks) == 1
        assert report.emergent_risks[0].emergent_risk is True

    def test_domain_breakdown_field_present(self):
        from app.models.report import GapReport, ReportSummary
        report = GapReport(
            job_id="test-job",
            summary=ReportSummary(),
            domain_breakdown={"employment": 2},
        )
        assert report.domain_breakdown["employment"] == 2
