"""Pydantic models for compliance reports."""

from typing import Optional

from pydantic import BaseModel, Field


class LegalReference(BaseModel):
    """A reference to a specific legal text node."""

    node_id: str = Field(..., description="e.g. art-50-1")
    text: str = Field(..., description="Excerpt of the legal text")
    article: Optional[str] = None
    annex: Optional[str] = None


class ComplianceGap(BaseModel):
    """A single compliance gap identified during analysis."""

    id: str
    severity: str = Field(..., description="high | medium | low")
    title: str
    description: str
    suggestion: str
    tags: list[str] = Field(default_factory=list)
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    references: list[LegalReference] = Field(default_factory=list)


class ReportSummary(BaseModel):
    """Summary statistics of the compliance report."""

    high_risk: int = 0
    medium_risk: int = 0
    low_risk: int = 0
    total_gaps: int = 0


class GapReport(BaseModel):
    """Full compliance gap analysis report."""

    job_id: str
    summary: ReportSummary
    gaps: list[ComplianceGap] = Field(default_factory=list)
    system_features: list[dict] = Field(default_factory=list)
    generated_at: Optional[str] = None
