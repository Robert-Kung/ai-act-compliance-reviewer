"""LangGraph Multi-Agent Orchestrator.

Defines the StateGraph for the compliance analysis pipeline:
  System Analyzer → Legal Retriever → Compliance Auditor → Report Synthesizer

The Router/Orchestrator logic is embedded in conditional edges.
Includes job execution with real-time message broadcasting via callback.
"""

import asyncio
import hashlib
import operator
import time
from typing import Annotated, Any, Awaitable, Callable, Literal, Optional, TypedDict, Union

from typing_extensions import NotRequired

from app.constants import MAX_CONCURRENT_LLM_CALLS

import structlog
from langgraph.graph import END, StateGraph

from app.models.agent import AgentMessage, AgentName, AgentStatus
from app.models.report import ComplianceGap, GapReport

_log = structlog.get_logger()


class SystemFeature(TypedDict):
    """A feature/component extracted from the system architecture."""

    name: str
    description: str
    # Two-axis EU AI Act compliance taxonomy
    risk_domain: str  # Annex III domain or "general_purpose"
    capabilities: list[str]  # Article 50 triggers: human_interaction, synthetic_generation, emotion_recognition
    annex_iii_ref: str  # e.g. "III.4.1", empty string if general_purpose
    article_50_applies: bool  # True if capabilities is non-empty
    # Provenance from Map-Reduce chunking
    source_section: str  # e.g. "Section 3.2"
    header_path: str  # e.g. "## Architecture > ### AI Components"
    raw_text_hash: str  # MD5 of the original chunk text before enrichment
    # Legacy field kept for backward compat during transition
    risk_indicators: list[str]
    # Lane D (rag-data-and-graph-alignment): preserve original-language name
    # and carry graph-traversal hints from Analyzer → Retriever.
    original_name: NotRequired[str]
    legal_concepts: NotRequired[list[str]]
    triggered_actors: NotRequired[list[str]]


SelectionReason = Literal[
    "rule",
    "graph_concept",
    "graph_actor",
    "graph_reference",
    "vector_rerank",
    "vector_fallback",
]


class LegalChunk(TypedDict):
    """A retrieved legal text chunk with metadata."""

    node_id: str
    article: str
    text: str
    relevance_score: float
    related_nodes: list[str]
    # Lane C (rag-data-and-graph-alignment): which retrieval stage selected this chunk.
    selection_reason: NotRequired[SelectionReason]
    # Parent article id from the Qdrant payload (e.g. "art-5" for chunk "art-5-p1").
    # Annex / Definition chunks may omit this — fall back to node_id.
    article_id: NotRequired[str]


class ComplianceState(TypedDict):
    """The shared state flowing through the LangGraph pipeline."""

    # Input
    job_id: str
    document_text: str
    filename: str
    language: str  # target locale for generated report ("en" | "zh-Hant")

    # Agent outputs (accumulated)
    system_features: list[SystemFeature]
    intended_purpose: str  # Extracted by Analyzer, used by Topology Auditor
    retrieval_results: dict[str, list[LegalChunk]]  # feature_name → chunks (per-feature attribution)
    compliance_gaps: list[ComplianceGap]
    final_report: GapReport | None

    # Execution tracking
    messages: Annotated[list[AgentMessage], operator.add]
    current_step: str
    iteration_count: int
    context_retry_count: int  # Tracks Auditor needs_more_context retries only (max 1)


# --- Node Functions ---


async def analyze_system(state: ComplianceState) -> dict:
    """System Analyzer Agent: Map-Reduce across document chunks, then dedup + sort."""
    from app.services.analyzer import run_analyzer_on_chunk, reduce_features
    from app.services.chunker import StructureAwareChunker, enrich_chunk

    _t0 = time.monotonic()
    filename = state.get("filename", "document")
    document_text = state["document_text"]

    # Map phase: split into chunks
    chunker = StructureAwareChunker()
    chunks = chunker.split(document_text, filename)
    if not chunks:
        # Fallback to treating entire text as single chunk
        from app.services.chunker import DocumentChunk
        chunks = [DocumentChunk(
            text=document_text,
            header_path="",
            source_section="",
            raw_text_hash=hashlib.md5(document_text.encode()).hexdigest(),
        )]

    # Enrich each chunk with document-level context
    enriched = [(chunk, enrich_chunk(chunk, filename)) for chunk in chunks]

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)

    async def analyze_with_semaphore(chunk, enriched_text):
        async with semaphore:
            return await run_analyzer_on_chunk(enriched_text, chunk)

    per_chunk_results = await asyncio.gather(
        *[analyze_with_semaphore(chunk, text) for chunk, text in enriched],
        return_exceptions=True,
    )

    # Flatten, skip failed chunks
    all_features = []
    for result in per_chunk_results:
        if isinstance(result, Exception):
            continue
        all_features.extend(result)

    # Reduce phase: merge + dedup + priority sort + extract intended_purpose
    features, intended_purpose = reduce_features(all_features)

    _duration_ms = int((time.monotonic() - _t0) * 1000)
    _log.info("agent_completed", agent="System_Analyzer", job_id=state.get("job_id"),
              duration_ms=_duration_ms, chunks=len(chunks), features_extracted=len(features))

    return {
        "system_features": features,
        "intended_purpose": intended_purpose,
        "current_step": "analyzer_done",
        "messages": [
            AgentMessage(
                agent=AgentName.SYSTEM_ANALYZER,
                status=AgentStatus.WORKING,
                message=f"Analyzing {len(chunks)} document chunks in parallel...",
            ),
            AgentMessage(
                agent=AgentName.SYSTEM_ANALYZER,
                status=AgentStatus.DONE,
                message=f"Extracted {len(features)} system features from {len(chunks)} chunks.",
                duration_ms=_duration_ms,
            ),
        ],
    }


async def retrieve_legal(state: ComplianceState) -> dict:
    """Legal Retriever Agent: Query vector + graph DB for relevant legislation."""
    from app.services.retriever import run_retriever

    _t0 = time.monotonic()
    # run_retriever now returns dict[feature_name, list[LegalChunk]]
    new_results = await run_retriever(state["system_features"])
    # Merge with previous results on context retry — merge per feature, dedup by node_id
    existing = state.get("retrieval_results", {})
    merged: dict[str, list[LegalChunk]] = dict(existing)
    for feature_name, chunks in new_results.items():
        prev_ids = {c["node_id"] for c in merged.get(feature_name, [])}
        merged[feature_name] = merged.get(feature_name, []) + [
            c for c in chunks if c["node_id"] not in prev_ids
        ]
    total_chunks = sum(len(v) for v in merged.values())
    _duration_ms = int((time.monotonic() - _t0) * 1000)
    _log.info("agent_completed", agent="Legal_Retriever", job_id=state.get("job_id"),
              duration_ms=_duration_ms, features=len(merged), total_chunks=total_chunks)

    return {
        "retrieval_results": merged,
        "current_step": "retriever_done",
        "messages": [
            AgentMessage(
                agent=AgentName.LEGAL_RETRIEVER,
                status=AgentStatus.WORKING,
                message="Querying vector and graph databases for relevant legislation...",
            ),
            AgentMessage(
                agent=AgentName.LEGAL_RETRIEVER,
                status=AgentStatus.DONE,
                message=f"Retrieved {total_chunks} legal chunks across {len(merged)} features.",
                duration_ms=_duration_ms,
            ),
        ],
    }


async def audit_compliance(state: ComplianceState) -> dict:
    """Compliance Auditor Agent: Perform gap analysis."""
    from app.services.auditor import run_auditor

    _t0 = time.monotonic()
    gaps = await run_auditor(
        state["system_features"],
        state["retrieval_results"],
        state.get("intended_purpose", ""),
        language=state.get("language", "en"),
    )
    needs_more = any(g.needs_more_context for g in gaps)
    _duration_ms = int((time.monotonic() - _t0) * 1000)
    _log.info("agent_completed", agent="Compliance_Auditor", job_id=state.get("job_id"),
              duration_ms=_duration_ms, gaps=len(gaps), needs_more_context=needs_more)

    return {
        "compliance_gaps": gaps,
        "current_step": "auditor_done",
        "context_retry_count": state.get("context_retry_count", 0) + (1 if needs_more else 0),
        "messages": [
            AgentMessage(
                agent=AgentName.COMPLIANCE_AUDITOR,
                status=AgentStatus.WORKING,
                message="Performing compliance gap analysis against EU AI Act...",
            ),
            AgentMessage(
                agent=AgentName.COMPLIANCE_AUDITOR,
                status=AgentStatus.DONE,
                message=f"Identified {len(gaps)} compliance gaps.",
                duration_ms=_duration_ms,
            ),
        ],
    }


async def synthesize_report(state: ComplianceState) -> dict:
    """Report Synthesizer Agent: Generate the final structured report."""
    from app.services.synthesizer import run_synthesizer

    _t0 = time.monotonic()
    report = await run_synthesizer(
        state["job_id"],
        state["compliance_gaps"],
        system_features=[dict(f) for f in state.get("system_features", [])],
        language=state.get("language", "en"),
    )
    _duration_ms = int((time.monotonic() - _t0) * 1000)
    _log.info("agent_completed", agent="Report_Synthesizer", job_id=state.get("job_id"),
              duration_ms=_duration_ms, gaps_in_report=report.summary.total_gaps)

    return {
        "final_report": report,
        "current_step": "done",
        "messages": [
            AgentMessage(
                agent=AgentName.REPORT_SYNTHESIZER,
                status=AgentStatus.WORKING,
                message="Synthesizing final compliance report...",
            ),
            AgentMessage(
                agent=AgentName.REPORT_SYNTHESIZER,
                status=AgentStatus.DONE,
                message="Final report generated.",
                duration_ms=_duration_ms,
            ),
        ],
    }


# --- Conditional Edges ---


def route_after_retriever(state: ComplianceState) -> str:
    """Proceed to audit; retrieval retries (FALLBACK_QUERIES) are handled inside retrieve_legal()."""
    return "audit"


def route_after_auditor(state: ComplianceState) -> str:
    """If auditor flags needs_more_context and retry budget remains, route back to retriever."""
    gaps = state.get("compliance_gaps", [])
    needs_more = any(g.needs_more_context for g in gaps)
    if needs_more and state.get("context_retry_count", 0) < 1:
        return "retrieve"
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
    graph.add_conditional_edges(
        "retrieve",
        route_after_retriever,
        {"retrieve": "retrieve", "audit": "audit"},
    )
    graph.add_conditional_edges(
        "audit",
        route_after_auditor,
        {"synthesize": "synthesize", "retrieve": "retrieve"},
    )
    graph.add_edge("synthesize", END)

    return graph


# Compiled graph (reusable)
compliance_pipeline = build_compliance_graph().compile()


# --- Job Execution ---

# Type for message callback (used by WebSocket broadcaster)
MessageCallback = Callable[[AgentMessage], Awaitable[None]]

# Type for per-step state-update callback (D7' — orchestrator stays decoupled
# from job_store; router supplies a callback that writes to the store).
# Partial ComplianceState dict — each node returns only the keys it owns.
StateUpdateCallback = Callable[[dict[str, Any]], Awaitable[None]]


async def run_compliance_job(
    job_id: str,
    document_text: str,
    filename: str,
    on_message: Optional[MessageCallback] = None,
    on_state_update: Optional[StateUpdateCallback] = None,
    language: str = "en",
) -> GapReport:
    """
    Execute the full compliance analysis pipeline for a job.

    Args:
        job_id: Unique job identifier.
        document_text: Full text of the uploaded document.
        filename: Original filename.
        on_message: Optional callback invoked for each agent message (for WebSocket push).
        on_state_update: Optional callback invoked for each agent's node_output
            dict (D7' — for debug snapshot persistence). The callback receives
            the raw partial-state dict returned by a node; callers are expected
            to wrap any side-effecting body in try/except (D15) to avoid
            blocking the pipeline on storage failures.

    Returns:
        The final GapReport.
    """
    initial_state: ComplianceState = {
        "job_id": job_id,
        "document_text": document_text,
        "filename": filename,
        "language": language if language == "zh-Hant" else "en",
        "system_features": [],
        "intended_purpose": "",
        "retrieval_results": {},
        "compliance_gaps": [],
        "final_report": None,
        "messages": [],
        "current_step": "starting",
        "iteration_count": 0,
        "context_retry_count": 0,
    }

    # Notify: pipeline starting
    if on_message:
        await on_message(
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
        for _node_name, node_output in state_update.items():
            if not isinstance(node_output, dict):
                continue
            # Broadcast any new messages from this step (existing pattern)
            if on_message and "messages" in node_output:
                for msg in node_output["messages"]:
                    if isinstance(msg, AgentMessage):
                        await on_message(msg)
            # Broadcast the partial state to the debug store (D7')
            if on_state_update:
                await on_state_update(node_output)

    # Extract final report from last state
    if final_state and "synthesize" in final_state:
        report = final_state["synthesize"].get("final_report")
        if report:
            return report

    # Pipeline completed without reaching synthesize — treat as failure
    raise RuntimeError(
        f"Pipeline for job '{job_id}' did not produce a report. "
        f"Last state keys: {list(final_state.keys()) if final_state else 'none'}"
    )
