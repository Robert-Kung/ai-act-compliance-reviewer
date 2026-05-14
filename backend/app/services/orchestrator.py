"""LangGraph Multi-Agent Orchestrator.

Defines the StateGraph for the compliance analysis pipeline:
  System Analyzer → Legal Retriever → Compliance Auditor → Report Synthesizer

The Router/Orchestrator logic is embedded in conditional edges.
"""

from typing import Annotated, TypedDict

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
