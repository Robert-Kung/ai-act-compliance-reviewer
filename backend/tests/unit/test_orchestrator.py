"""Unit tests for orchestrator.py — conditional routing + state callback."""

from unittest.mock import AsyncMock

import pytest

from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.models.report import ComplianceGap, GapReport, ReportSummary
from app.services import orchestrator as orch_mod
from app.services.orchestrator import (
    route_after_auditor,
    route_after_retriever,
    run_compliance_job,
)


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


# ---------------------------------------------------------------------------
# on_state_update callback (D7' + D15)
# ---------------------------------------------------------------------------


class _FakePipeline:
    """Mimics LangGraph compliance_pipeline.astream() output without running real agents."""

    def __init__(self, report: GapReport):
        self._report = report

    async def astream(self, _initial_state):
        # Each yielded dict represents one node's output (node_name -> node_output dict).
        msg = AgentMessage(
            agent=AgentName.SYSTEM_ANALYZER,
            status=AgentStatus.DONE,
            message="extracted features",
        )
        yield {"analyze": {"system_features": [{"name": "X"}], "messages": [msg]}}
        yield {"retrieve": {"retrieval_results": {"X": []}, "messages": []}}
        yield {"audit": {"compliance_gaps": []}}
        yield {"synthesize": {"final_report": self._report}}


@pytest.fixture
def fake_pipeline(monkeypatch):
    """Replace the real compiled LangGraph pipeline with a fake one."""
    report = GapReport(job_id="j1", summary=ReportSummary(total_gaps=0))
    fp = _FakePipeline(report)
    monkeypatch.setattr(orch_mod, "compliance_pipeline", fp)
    return report


class TestStateUpdateCallback:
    @pytest.mark.asyncio
    async def test_callback_invoked_per_agent(self, fake_pipeline):
        spy = AsyncMock()
        await run_compliance_job("j1", "doc text", "f.md", on_state_update=spy)
        # 4 nodes in the fake pipeline → 4 callback invocations.
        assert spy.await_count == 4
        # First call carries the analyzer's partial output.
        first_arg = spy.await_args_list[0].args[0]
        assert first_arg.get("system_features") == [{"name": "X"}]

    @pytest.mark.asyncio
    async def test_none_callback_backward_compat(self, fake_pipeline):
        """Pipeline must still complete when on_state_update is None."""
        report = await run_compliance_job("j1", "doc text", "f.md")
        assert isinstance(report, GapReport)

    @pytest.mark.asyncio
    async def test_callback_failure_does_not_block_pipeline(self, fake_pipeline):
        """D15: a raising callback must NOT prevent the report from being produced.

        The orchestrator itself doesn't try/except the callback (that's the
        router's job per D15); but the wrapper at the router layer absorbs
        failures. Here we simulate the router's safety wrapper and verify the
        pipeline still completes when the underlying callback raises.
        """
        async def raising_inner(_partial):
            raise RuntimeError("simulated storage failure")

        warnings: list[Exception] = []

        async def safe_wrapper(partial):
            try:
                await raising_inner(partial)
            except Exception as e:  # mirrors documents.py wrapper
                warnings.append(e)

        report = await run_compliance_job(
            "j1", "doc text", "f.md", on_state_update=safe_wrapper
        )
        assert isinstance(report, GapReport)
        assert len(warnings) == 4  # one per node_output
        assert all(isinstance(w, RuntimeError) for w in warnings)

    @pytest.mark.asyncio
    async def test_message_callback_still_works_alongside_state_callback(
        self, fake_pipeline
    ):
        """Existing on_message broadcasting must not regress."""
        msgs: list[AgentMessage] = []

        async def on_msg(m):
            msgs.append(m)

        spy = AsyncMock()
        await run_compliance_job(
            "j1", "doc", "f.md", on_message=on_msg, on_state_update=spy
        )
        # One ROUTER start message + one DONE message from the analyzer node.
        assert any(m.agent == AgentName.ROUTER for m in msgs)
        assert any(m.agent == AgentName.SYSTEM_ANALYZER for m in msgs)
        assert spy.await_count == 4
