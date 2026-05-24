# frontend-debug-view Specification

## Purpose
TBD - created by archiving change frontend-phase1. Update Purpose after archive.
## Requirements
### Requirement: Job Detail Debug Route
The frontend SHALL provide a `/jobs/:job_id` route that renders a debug view for a single analysis job.

#### Scenario: Debug route fetches snapshot
- **WHEN** the user navigates to `/jobs/{job_id}`
- **THEN** the page fetches `GET /api/v1/jobs/{job_id}/debug` once on mount

#### Scenario: Loading and error states
- **WHEN** the snapshot fetch is in flight
- **THEN** a loading indicator is shown
- **WHEN** the fetch returns 404
- **THEN** a "Job not found" message is shown
- **WHEN** the fetch returns 5xx or network errors
- **THEN** a generic error state with retry action is shown

---

### Requirement: Pipeline Graph Component
The debug view SHALL render a static visualization of the LangGraph pipeline showing all four agents.

#### Scenario: All four agents rendered
- **WHEN** the debug view loads with a valid snapshot
- **THEN** four agent node cards are rendered in pipeline order: System Analyzer → Legal Retriever → Compliance Auditor → Report Synthesizer

#### Scenario: Agent node shows status and duration
- **WHEN** an agent node is rendered
- **THEN** it displays the agent's final status (DONE / WORKING / ERROR / PENDING) as a chip, plus duration in seconds if completed

#### Scenario: Retry count displayed
- **WHEN** the snapshot's `context_retry_count` > 0
- **THEN** the affected edge (Retriever → Auditor) is visually marked (e.g., red color, "retry x1" label)

#### Scenario: Error detail shown
- **WHEN** an agent has status ERROR
- **THEN** the agent card displays the error message returned by the backend

#### Scenario: Static rendering, no interactive graph library
- **WHEN** the pipeline graph component is implemented
- **THEN** it uses Tailwind layout + motion + inline SVG; it does NOT depend on d3, reactflow, or cytoscape

---

### Requirement: Per-Feature Retrieval View
The debug view SHALL render the retriever's per-feature retrieved chunks.

#### Scenario: Chunks grouped by feature
- **WHEN** the snapshot's `retrieval_results` is present
- **THEN** chunks are grouped by feature name and rendered in feature order, each group collapsible

#### Scenario: Chunk fields displayed
- **WHEN** a chunk is rendered
- **THEN** it displays `node_id`, `article`, `text`, and `relevance_score`

#### Scenario: Only retrieved chunks shown
- **WHEN** the retrieval view renders
- **THEN** only chunks that passed `min_score` filtering and were sent to the LLM are displayed; dropped chunks are NOT shown in Phase 1

#### Scenario: Missing retrieval_results
- **WHEN** `retrieval_results` is null (pipeline failed before retriever, or retriever errored)
- **THEN** an empty state explains why retrieval data is unavailable

---

### Requirement: Message Log Timeline
The debug view SHALL render the complete message timeline from the job.

#### Scenario: Messages in chronological order
- **WHEN** the debug view renders the message log
- **THEN** messages are ordered by timestamp ascending

#### Scenario: Message fields displayed
- **WHEN** a message row is rendered
- **THEN** it shows timestamp, agent name, status, message text, and `duration_ms` when present

---

### Requirement: Graceful Partial Snapshot Rendering
The debug view SHALL render correctly when the pipeline failed partway and some snapshot fields are null.

#### Scenario: Pipeline failed mid-flow
- **WHEN** `system_features` is populated but `retrieval_results` is null
- **THEN** the Analyzer card shows DONE, the Retriever card shows ERROR/PENDING, and the retrieval view shows an empty state
- **AND** the page does NOT crash or display undefined errors

