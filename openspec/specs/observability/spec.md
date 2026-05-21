# observability Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: structlog Span Per Agent
Each Agent MUST emit a structured log entry on completion using `structlog`.

#### Scenario: Agent completion span logged
- WHEN any Agent (Analyzer, Retriever, Auditor, Synthesizer) completes
- THEN `structlog.info("agent_completed", ...)` is called with fields:
  `agent`, `job_id`, `duration_ms`, `llm_calls`, `tokens_in`, `tokens_out`, `retrieval_count`, `retry_count`

#### Scenario: Duration measured accurately
- WHEN an Agent function starts and ends
- THEN `duration_ms` is the wall-clock elapsed time in milliseconds for that agent's execution

#### Scenario: Token counts tracked
- WHEN an LLM call completes
- THEN `tokens_in` and `tokens_out` are accumulated per agent and included in the span

---

### Requirement: WebSocket Message Timing Fields
Agent WebSocket messages MUST include timing and token information.

#### Scenario: DONE message includes duration
- WHEN an Agent broadcasts its DONE `AgentMessage`
- THEN the message includes `duration_ms` (int, milliseconds)
- AND `tokens_used` (int, total tokens for that agent's LLM calls)

#### Scenario: Frontend AgentTrail displays timing
- WHEN the frontend `AgentTrail` component receives a DONE message with `duration_ms`
- THEN it displays the duration next to the agent name (e.g., "Analyzer — 3.2s")

---

### Requirement: Classified Retry Strategy
LLM call errors MUST be classified as retryable or non-retryable, with different handling for each.

#### Scenario: Rate limit error retried with backoff
- GIVEN an LLM call raises `RateLimitError`
- WHEN the error handler processes it
- THEN the call is retried with exponential backoff: 1s → 2s → 4s
- AND at most 3 retries before failing

#### Scenario: API timeout retried with backoff
- GIVEN an LLM call raises `APITimeoutError`
- WHEN the error handler processes it
- THEN the same exponential backoff strategy applies (1s → 2s → 4s, max 3 retries)

#### Scenario: Malformed JSON response is non-retryable
- GIVEN an LLM call returns malformed JSON that cannot be parsed
- WHEN the error handler processes it
- THEN the job fails immediately (no retry)
- AND the failure reason is `"MalformedJSONResponse"`

#### Scenario: HallucinationError is non-retryable
- GIVEN `validate_references()` raises `HallucinationError`
- WHEN the error handler processes it
- THEN the specific gap is discarded and the error is logged
- AND the pipeline does NOT retry the same LLM call (retrying with the same context won't fix hallucination)

#### Scenario: QdrantConnectionError fails fast for high-risk features
- GIVEN Qdrant is unreachable when retrieving chunks for an Annex III feature
- WHEN the error handler processes it
- THEN `job.status` is set to `FAILED` immediately (no retry)

---

### Requirement: AgentTrail ERROR State Fix
The frontend `AgentTrail.tsx` component MUST handle `AgentStatus.ERROR` status correctly.

#### Scenario: Error state stops spinner
- GIVEN an Agent broadcasts a message with `status = AgentStatus.ERROR`
- WHEN `AgentTrail` receives it
- THEN the spinner for that agent stops
- AND an error badge is displayed next to the agent name

#### Scenario: Error message displayed
- GIVEN the error message includes a `detail` field
- WHEN `AgentTrail` renders
- THEN the error detail text is visible to the user (not just a generic "Error" label)

#### Scenario: Subsequent agents not affected
- GIVEN the Analyzer agent fails
- WHEN the ERROR status is received
- THEN agents that haven't started yet remain in their initial idle state (not shown as errored)

