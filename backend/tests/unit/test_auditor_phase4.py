"""Unit tests for Phase 4 auditor: validate_references, confidence tiers, Two-Pass logic."""

import pytest

from app.models.report import ComplianceGap, LegalReference
from app.services.auditor import (
    HallucinationError,
    _assign_confidence_tiers,
    _compress_for_topology,
    validate_references,
)
from app.services.orchestrator import LegalChunk, SystemFeature


def make_chunk(node_id: str) -> LegalChunk:
    return LegalChunk(
        node_id=node_id,
        article="Article X",
        text="Legal text here.",
        relevance_score=0.01,
        related_nodes=[],
    )


def make_gap(gap_id="gap-01", confidence=0.8, refs=None, needs_more=False) -> ComplianceGap:
    return ComplianceGap(
        id=gap_id,
        severity="high",
        title="Test Gap",
        description="desc",
        suggestion="fix",
        confidence=confidence,
        needs_more_context=needs_more,
        references=refs or [],
    )


class TestValidateReferences:
    def test_valid_reference_sets_verified_true(self):
        chunk = make_chunk("art-13-para-2")
        ref = LegalReference(node_id="art-13-para-2", text="Art 13 text")
        gap = make_gap(refs=[ref])
        result = validate_references([gap], [chunk])
        assert result[0].references[0].verified is True
        assert result[0].verified_references is True

    def test_hallucinated_reference_raises_error(self):
        chunk = make_chunk("art-13-para-2")
        ref = LegalReference(node_id="art-999", text="Does not exist")
        gap = make_gap(refs=[ref])
        with pytest.raises(HallucinationError) as exc_info:
            validate_references([gap], [chunk])
        assert "art-999" in str(exc_info.value)
        assert "Fabricated reference" in str(exc_info.value)

    def test_empty_references_passes(self):
        chunk = make_chunk("art-13")
        gap = make_gap(refs=[])
        result = validate_references([gap], [chunk])
        assert result[0].verified_references is True

    def test_multiple_gaps_all_valid(self):
        chunks = [make_chunk("art-13"), make_chunk("art-22")]
        gaps = [
            make_gap("gap-01", refs=[LegalReference(node_id="art-13", text="x")]),
            make_gap("gap-02", refs=[LegalReference(node_id="art-22", text="y")]),
        ]
        result = validate_references(gaps, chunks)
        assert all(g.verified_references for g in result)

    def test_no_retrieved_chunks_raises_for_any_reference(self):
        ref = LegalReference(node_id="art-13", text="text")
        gap = make_gap(refs=[ref])
        with pytest.raises(HallucinationError):
            validate_references([gap], [])


class TestConfidenceTiers:
    def test_confirmed_tier_at_080(self):
        gap = make_gap(confidence=0.80)
        result = _assign_confidence_tiers([gap])
        assert result[0].confidence_tier == "confirmed"

    def test_potential_tier_at_040(self):
        gap = make_gap(confidence=0.40)
        result = _assign_confidence_tiers([gap])
        assert result[0].confidence_tier == "potential"

    def test_noise_filtered_below_040(self):
        gap = make_gap(confidence=0.39)
        result = _assign_confidence_tiers([gap])
        assert len(result) == 0  # Noise filtered out

    def test_noise_at_zero(self):
        gap = make_gap(confidence=0.0)
        result = _assign_confidence_tiers([gap])
        assert len(result) == 0

    def test_boundary_079_is_potential_not_confirmed(self):
        gap = make_gap(confidence=0.79)
        result = _assign_confidence_tiers([gap])
        assert result[0].confidence_tier == "potential"

    def test_mixed_tiers(self):
        gaps = [
            make_gap("g1", confidence=0.9),   # confirmed
            make_gap("g2", confidence=0.5),   # potential
            make_gap("g3", confidence=0.1),   # noise — filtered
        ]
        result = _assign_confidence_tiers(gaps)
        assert len(result) == 2
        tiers = {g.id: g.confidence_tier for g in result}
        assert tiers["g1"] == "confirmed"
        assert tiers["g2"] == "potential"


class TestMicroAuditStructure:
    def test_needs_more_context_gap_has_bool_field(self):
        gap = make_gap(needs_more=True)
        assert gap.needs_more_context is True
        assert isinstance(gap.needs_more_context, bool)

    def test_emergent_risk_flag_on_topology_gap(self):
        gap = ComplianceGap(
            id="emergent-01",
            severity="high",
            title="Emergent Risk",
            description="cross-feature risk",
            suggestion="fix",
            emergent_risk=True,
        )
        assert gap.emergent_risk is True
