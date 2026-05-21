# schema-updates Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: LangGraph Pipeline Routing (retriever_retries → context_retry_count)
`route_after_auditor()` and `route_after_retriever()` MUST use `context_retry_count` (max 1) for Auditor retry tracking, separate from the FALLBACK_QUERIES loop inside `retrieve_legal()`.

#### Scenario: Auditor requests more context
- GIVEN `context_retry_count < 1`
- WHEN any gap has `needs_more_context: True`
- THEN state routes back to Retriever and `context_retry_count` increments

#### Scenario: Max context retries reached
- GIVEN `context_retry_count >= 1`
- WHEN any gap still has `needs_more_context: True`
- THEN pipeline proceeds to Synthesizer (not retry)

#### Scenario: FALLBACK_QUERIES retries are local
- WHEN coverage check finds missing required articles inside `retrieve_legal()`
- THEN retry loop runs locally (not via LangGraph routing)
- AND does NOT increment `context_retry_count`

