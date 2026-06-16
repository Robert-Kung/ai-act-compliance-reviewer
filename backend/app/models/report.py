"""Pydantic models for compliance reports."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class LegalReference(BaseModel):
    """A reference to a specific legal text node."""

    node_id: str = Field(..., description="e.g. art-50-1")
    text: str = Field(..., description="Excerpt of the legal text")
    article: Optional[str] = None
    annex: Optional[str] = None
    verified: bool = False  # True if node_id confirmed in retrieved chunks by validate_references()


class ComplianceGap(BaseModel):
    """A single compliance gap identified during analysis."""

    id: str
    severity: Literal["high", "medium", "low"] = Field(..., description="Severity level")
    title: str
    description: str
    suggestion: str
    tags: list[str] = Field(default_factory=list)
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    references: list[LegalReference] = Field(default_factory=list)
    # Structured retry signal — replaces id == "needs_more_context" string sentinel
    needs_more_context: bool = False
    # Confidence tier assigned post-audit (confirmed ≥0.80, potential 0.40–0.79, noise <0.40)
    confidence_tier: Literal["confirmed", "potential", "noise"] = "potential"
    # True when all references passed validate_references()
    verified_references: bool = False
    # True for gaps produced by Topology Auditor (cross-feature emergent risks)
    emergent_risk: bool = False
    # Lane D (rag-data-and-graph-alignment): obligation entry ids this gap is
    # grounded in (from obligations.json). Empty list when gap was grounded
    # only in chunk text (soft-degrade fallback when no obligation entries
    # exist for the cited article).
    obligation_ids: list[str] = Field(default_factory=list)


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
    emergent_risks: list[ComplianceGap] = Field(default_factory=list)
    domain_breakdown: dict[str, int] = Field(default_factory=dict)
    system_features: list[dict] = Field(default_factory=list)
    executive_summary: Optional[str] = None
    disclaimer: str = "This report is for informational purposes only and does not constitute legal advice."
    generated_at: Optional[str] = None
    # Locale the human-readable fields are written in. Defaults to "en" so reports
    # serialized before i18n still deserialize (back-compat).
    language: Literal["en", "zh-Hant"] = "en"
    # Set on machine-translated copies produced by translator.translate_report().
    machine_translated: bool = False
    # The original report's locale when machine_translated; None on native reports.
    source_language: Optional[str] = None
