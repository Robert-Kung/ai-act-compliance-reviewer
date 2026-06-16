"""Pydantic models for document-related operations."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    """Timezone-aware UTC now (replaces deprecated datetime.utcnow())."""
    return datetime.now(timezone.utc)


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    FAILED = "FAILED"


class DocumentUploadResponse(BaseModel):
    """Response after uploading a document for analysis."""

    job_id: str = Field(..., description="Unique job identifier")
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = Field(default_factory=_utcnow)


class JobStatusResponse(BaseModel):
    """Current status of an analysis job."""

    job_id: str
    status: JobStatus
    current_agent: Optional[str] = None
    progress_pct: int = Field(0, ge=0, le=100)
    error: Optional[str] = None


class JobSummary(BaseModel):
    """Lightweight summary row for the jobs index. Excludes report/messages/state."""

    job_id: str
    filename: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime] = None
    gap_count: Optional[int] = None
    error: Optional[str] = None
    # Generation locale of the report (None until DONE) — drives the jobs-list
    # language badge without translating the row.
    language: Optional[str] = None
