"""Unit tests for orchestrator.py — conditional routing logic."""

import pytest

from app.models.report import ComplianceGap
from app.services.orchestrator import route_after_auditor, route_after_retriever


class TestRouteAfterRetriever:
    def test_always_proceeds_to_audit(self):
        """FALLBACK_QUERIES retries are now handled inside retrieve_legal(), not via LangGraph routing."""
        state = {"retrieval_results": {}, "context_retry_count": 0}
        assert route_after_retriever(state) == "audit"

    def test_has_results_proceeds_to_audit(self):
        state = {
            "retrieval_results": {"Feature A": [{"node_id": "art-1", "text": "x"}]},
            "context_retry_count": 0,
        }
        assert route_after_retriever(state) == "audit"


class TestRouteAfterAuditor:
    def test_needs_more_context_field_triggers_retry(self):
        """Structured bool field — not string ID sentinel — triggers retry."""
        gap = ComplianceGap(
            id="gap-01",
            severity="low",
            title="Need more",
            description="d",
            suggestion="s",
            needs_more_context=True,
        )
        state = {"compliance_gaps": [gap], "context_retry_count": 0}
        assert route_after_auditor(state) == "retrieve"

    def test_needs_more_context_at_limit_proceeds(self):
        """context_retry_count >= 1 means we've used our one retry budget."""
        gap = ComplianceGap(
            id="gap-01",
            severity="low",
            title="Need more",
            description="d",
            suggestion="s",
            needs_more_context=True,
        )
        state = {"compliance_gaps": [gap], "context_retry_count": 1}
        assert route_after_auditor(state) == "synthesize"

    def test_normal_gaps_proceed_to_synthesize(self):
        gap = ComplianceGap(
            id="gap-01",
            severity="high",
            title="Missing disclosure",
            description="d",
            suggestion="s",
            needs_more_context=False,
        )
        state = {"compliance_gaps": [gap], "context_retry_count": 0}
        assert route_after_auditor(state) == "synthesize"

    def test_empty_gaps_proceed_to_synthesize(self):
        state = {"compliance_gaps": [], "context_retry_count": 0}
        assert route_after_auditor(state) == "synthesize"

    def test_old_string_sentinel_does_not_trigger_retry(self):
        """Regression: gap with id='needs_more_context' but needs_more_context=False must NOT retry."""
        gap = ComplianceGap(
            id="needs_more_context",
            severity="low",
            title="Old sentinel",
            description="d",
            suggestion="s",
            needs_more_context=False,
        )
        state = {"compliance_gaps": [gap], "context_retry_count": 0}
        assert route_after_auditor(state) == "synthesize"
