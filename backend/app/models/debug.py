"""Pydantic models for the /debug endpoint snapshot.

The snapshot is a flattened, API-boundary view of a Job plus its in-flight
ComplianceState (D11 — Job holds a single `state: Optional[ComplianceState]`).
Partial states are common (pipeline still running, or failed mid-way), so all
intermediate fields are Optional.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional

from pydantic import BaseModel

from app.models import JobStatus
from app.models.agent import AgentMessage
from app.models.report import ComplianceGap, GapReport

if TYPE_CHECKING:  # pragma: no cover
    from app.services.job_store import Job


class JobDebugSnapshot(BaseModel):
    """Full debug view of a job — Job metadata + flattened ComplianceState."""

    job_id: str
    filename: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime] = None
    error: Optional[str] = None

    # Flattened from Job.state (ComplianceState TypedDict)
    system_features: Optional[list[dict[str, Any]]] = None
    intended_purpose: Optional[str] = None
    retrieval_results: Optional[dict[str, list[dict[str, Any]]]] = None
    compliance_gaps: Optional[list[ComplianceGap]] = None
    final_report: Optional[GapReport] = None
    current_step: Optional[str] = None
    iteration_count: int = 0
    context_retry_count: int = 0

    # Pipeline observation
    messages: list[AgentMessage] = []

    @classmethod
    def from_job(cls, job: "Job") -> "JobDebugSnapshot":
        """Assemble from Job + Job.state.

        Job.state is None when the pipeline hasn't yielded any node_output yet;
        in that case every intermediate field is None / 0 / empty default.
        """
        s: dict[str, Any] = dict(job.state) if job.state else {}
        return cls(
            job_id=job.job_id,
            filename=job.filename,
            status=job.status,
            created_at=job.created_at,
            completed_at=job.completed_at,
            error=job.error,
            system_features=s.get("system_features"),
            intended_purpose=s.get("intended_purpose"),
            retrieval_results=s.get("retrieval_results"),
            compliance_gaps=s.get("compliance_gaps"),
            final_report=s.get("final_report") or job.report,
            current_step=s.get("current_step"),
            iteration_count=s.get("iteration_count", 0) or 0,
            context_retry_count=s.get("context_retry_count", 0) or 0,
            messages=list(job.messages),
        )
