"""LangGraph Multi-Agent Orchestrator.

Defines the StateGraph for the compliance analysis pipeline:
  System Analyzer → Legal Retriever → Compliance Auditor → Report Synthesizer

The Router/Orchestrator logic is embedded in conditional edges.
Includes job execution with real-time message broadcasting via callback.
"""

import asyncio
from typing import Annotated, Callable, Optional, TypedDict

from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.models.report import ComplianceGap, GapReport


class SystemFeature(TypedDict):
    """A feature/component extracted from the system architecture."""

    name: str
    category: str  # e.g. "llm", "biometric", "decision_system", "data_processing"
    risk_indicators: list[str]
    description: str


class LegalChunk(TypedDict):
    """A retrieved legal text chunk with metadata."""

    node_id: str
    article: str
    text: str
    relevance_score: float
    related_nodes: list[str]


class ComplianceState(TypedDict):
    """The shared state flowing through the LangGraph pipeline."""

    # Input
    job_id: str
    document_text: str
    filename: str

    # Agent outputs (accumulated)
    system_features: list[SystemFeature]
    retrieval_results: list[LegalChunk]
    compliance_gaps: list[ComplianceGap]
    final_report: GapReport | None

    # Execution tracking
    messages: Annotated[list[AgentMessage], add_messages]
    current_step: str
    iteration_count: int
    retriever_retries: int  # max 2 retries if auditor needs more context


# --- Node Functions ---


async def analyze_system(state: ComplianceState) -> dict:
    """System Analyzer Agent: Extract system features from the document."""
    from app.services.analyzer import run_analyzer

    features = await run_analyzer(state["document_text"])
    return {
        "system_features": features,
        "current_step": "analyzer_done",
        "messages": [
            AgentMessage(
                agent=AgentName.SYSTEM_ANALYZER,
                status=AgentStatus.DONE,
                message=f"Extracted {len(features)} system features.",
            )
        ],
    }


async def retrieve_legal(state: ComplianceState) -> dict:
    """Legal Retriever Agent: Query vector + graph DB for relevant legislation."""
    from app.services.retriever import run_retriever

    results = await run_retriever(state["system_features"])
    return {
        "retrieval_results": results,
        "current_step": "retriever_done",
        "retriever_retries": state.get("retriever_retries", 0) + 1,
        "messages": [
            AgentMessage(
                agent=AgentName.LEGAL_RETRIEVER,
                status=AgentStatus.DONE,
                message=f"Retrieved {len(results)} legal chunks.",
            )
        ],
    }


async def audit_compliance(state: ComplianceState) -> dict:
    """Compliance Auditor Agent: Perform gap analysis."""
    from app.services.auditor import run_auditor

    gaps = await run_auditor(state["system_features"], state["retrieval_results"])
    return {
        "compliance_gaps": gaps,
        "current_step": "auditor_done",
        "messages": [
            AgentMessage(
                agent=AgentName.COMPLIANCE_AUDITOR,
                status=AgentStatus.DONE,
                message=f"Identified {len(gaps)} compliance gaps.",
            )
        ],
    }


async def synthesize_report(state: ComplianceState) -> dict:
    """Report Synthesizer Agent: Generate the final structured report."""
    from app.services.synthesizer import run_synthesizer

    report = await run_synthesizer(state["job_id"], state["compliance_gaps"])
    return {
        "final_report": report,
        "current_step": "done",
        "messages": [
            AgentMessage(
                agent=AgentName.REPORT_SYNTHESIZER,
                status=AgentStatus.DONE,
                message="Final report generated.",
            )
        ],
    }


# --- Conditional Edge: Should auditor retry retrieval? ---


def should_retry_retrieval(state: ComplianceState) -> str:
    """Router logic: if auditor flags insufficient context, retry retriever (max 2x)."""
    if state.get("retriever_retries", 0) >= 2:
        return "synthesize"
    # TODO: Check if auditor flagged "needs_more_context" in gaps
    return "synthesize"


# --- Build the Graph ---


def build_compliance_graph() -> StateGraph:
    """Construct the LangGraph StateGraph for the compliance pipeline."""
    graph = StateGraph(ComplianceState)

    # Add nodes
    graph.add_node("analyze", analyze_system)
    graph.add_node("retrieve", retrieve_legal)
    graph.add_node("audit", audit_compliance)
    graph.add_node("synthesize", synthesize_report)

    # Define edges
    graph.set_entry_point("analyze")
    graph.add_edge("analyze", "retrieve")
    graph.add_edge("retrieve", "audit")
    graph.add_conditional_edges(
        "audit",
        should_retry_retrieval,
        {"synthesize": "synthesize", "retrieve": "retrieve"},
    )
    graph.add_edge("synthesize", END)

    return graph


# Compiled graph (reusable)
compliance_pipeline = build_compliance_graph().compile()


# --- Job Execution ---

# Type for message callback (used by WebSocket broadcaster)
MessageCallback = Callable[[AgentMessage], None]


async def run_compliance_job(
    job_id: str,
    document_text: str,
    filename: str,
    on_message: Optional[MessageCallback] = None,
) -> GapReport:
    """
    Execute the full compliance analysis pipeline for a job.

    Args:
        job_id: Unique job identifier.
        document_text: Full text of the uploaded document.
        filename: Original filename.
        on_message: Optional callback invoked for each agent message (for WebSocket push).

    Returns:
        The final GapReport.
    """
    initial_state: ComplianceState = {
        "job_id": job_id,
        "document_text": document_text,
        "filename": filename,
        "system_features": [],
        "retrieval_results": [],
        "compliance_gaps": [],
        "final_report": None,
        "messages": [],
        "current_step": "starting",
        "iteration_count": 0,
        "retriever_retries": 0,
    }

    # Notify: pipeline starting
    if on_message:
        on_message(
            AgentMessage(
                agent=AgentName.ROUTER,
                status=AgentStatus.WORKING,
                message=f"Starting compliance analysis for '{filename}'...",
            )
        )

    # Stream through the graph
    final_state = None
    async for state_update in compliance_pipeline.astream(initial_state):
        final_state = state_update
        # Broadcast any new messages from this step
        if on_message:
            for node_name, node_output in state_update.items():
                if isinstance(node_output, dict) and "messages" in node_output:
                    for msg in node_output["messages"]:
                        if isinstance(msg, AgentMessage):
                            on_message(msg)

    # Extract final report from last state
    if final_state and "synthesize" in final_state:
        report = final_state["synthesize"].get("final_report")
        if report:
            return report

    # Fallback: create a minimal report
    return GapReport(
        job_id=job_id,
        summary={"high_risk": 0, "medium_risk": 0, "low_risk": 0, "total_gaps": 0},
        gaps=[],
    )
