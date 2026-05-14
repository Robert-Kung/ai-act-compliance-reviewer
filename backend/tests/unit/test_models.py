"""Unit tests for Pydantic models."""

import pytest

from app.models import DocumentUploadResponse, JobStatus, JobStatusResponse
from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.models.report import ComplianceGap, GapReport, LegalReference, ReportSummary


class TestDocumentModels:
    def test_upload_response_defaults(self):
        resp = DocumentUploadResponse(job_id="job_123")
        assert resp.status == JobStatus.QUEUED
        assert resp.job_id == "job_123"
        assert resp.created_at is not None

    def test_job_status_response(self):
        resp = JobStatusResponse(job_id="job_123", status=JobStatus.PROCESSING, progress_pct=50)
        assert resp.current_agent is None
        assert resp.progress_pct == 50


class TestAgentModels:
    def test_agent_message_creation(self):
        msg = AgentMessage(
            agent=AgentName.LEGAL_RETRIEVER,
            status=AgentStatus.WORKING,
            message="Querying vector DB...",
        )
        assert msg.agent == "Legal_Retriever"
        assert msg.timestamp is not None

    def test_agent_status_enum(self):
        assert AgentStatus.PENDING == "PENDING"
        assert AgentStatus.DONE == "DONE"


class TestReportModels:
    def test_compliance_gap_validation(self):
        gap = ComplianceGap(
            id="gap-01",
            severity="high",
            title="Missing transparency",
            description="No disclosure to users",
            suggestion="Add disclosure banner",
            tags=["transparency"],
            confidence=0.94,
            references=[
                LegalReference(node_id="art-50-1", text="Article 50 text...")
            ],
        )
        assert gap.confidence == 0.94
        assert len(gap.references) == 1

    def test_report_summary(self):
        summary = ReportSummary(high_risk=2, medium_risk=1, low_risk=3, total_gaps=6)
        assert summary.total_gaps == 6

    def test_gap_report_creation(self):
        report = GapReport(
            job_id="job_123",
            summary=ReportSummary(high_risk=1, total_gaps=1),
            gaps=[
                ComplianceGap(
                    id="gap-01",
                    severity="high",
                    title="Test",
                    description="Desc",
                    suggestion="Fix it",
                )
            ],
        )
        assert len(report.gaps) == 1

    def test_confidence_bounds(self):
        with pytest.raises(Exception):
            ComplianceGap(
                id="gap-01",
                severity="high",
                title="Test",
                description="Desc",
                suggestion="Fix",
                confidence=1.5,  # Out of bounds
            )
