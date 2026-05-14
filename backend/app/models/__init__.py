"""Pydantic models for document-related operations."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    FAILED = "FAILED"


class DocumentUploadResponse(BaseModel):
    """Response after uploading a document for analysis."""

    job_id: str = Field(..., description="Unique job identifier")
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = Field(default_factory=datetime.utcnow)


class JobStatusResponse(BaseModel):
    """Current status of an analysis job."""

    job_id: str
    status: JobStatus
    current_agent: Optional[str] = None
    progress_pct: int = Field(0, ge=0, le=100)
    error: Optional[str] = None
