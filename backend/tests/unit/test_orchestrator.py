"""Unit tests for orchestrator.py — conditional routing logic."""

import pytest

from app.models.report import ComplianceGap
from app.services.orchestrator import route_after_auditor, route_after_retriever


class TestRouteAfterRetriever:
    def test_empty_results_retries_under_limit(self):
        state = {"retrieval_results": [], "retriever_retries": 0}
        assert route_after_retriever(state) == "retrieve"

    def test_empty_results_at_retry_limit_proceeds(self):
        state = {"retrieval_results": [], "retriever_retries": 2}
        assert route_after_retriever(state) == "audit"

    def test_has_results_proceeds_to_audit(self):
        state = {"retrieval_results": [{"node_id": "art-1", "text": "x"}], "retriever_retries": 0}
        assert route_after_retriever(state) == "audit"


class TestRouteAfterAuditor:
    def test_needs_more_context_retries(self):
        gap = ComplianceGap(
            id="needs_more_context",
            severity="low",
            title="Need more",
            description="d",
            suggestion="s",
        )
        state = {"compliance_gaps": [gap], "retriever_retries": 1}
        assert route_after_auditor(state) == "retrieve"

    def test_needs_more_context_at_limit_proceeds(self):
        gap = ComplianceGap(
            id="needs_more_context",
            severity="low",
            title="Need more",
            description="d",
            suggestion="s",
        )
        state = {"compliance_gaps": [gap], "retriever_retries": 2}
        assert route_after_auditor(state) == "synthesize"

    def test_normal_gaps_proceed_to_synthesize(self):
        gap = ComplianceGap(
            id="gap-01",
            severity="high",
            title="Missing disclosure",
            description="d",
            suggestion="s",
        )
        state = {"compliance_gaps": [gap], "retriever_retries": 0}
        assert route_after_auditor(state) == "synthesize"
