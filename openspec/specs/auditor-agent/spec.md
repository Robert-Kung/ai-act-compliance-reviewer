# auditor-agent Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: LangGraph Pipeline Routing — needs_more_context Structured Field
`route_after_auditor()` MUST check the structured boolean field, not a string ID sentinel.

#### Scenario: Structured field triggers retry
- GIVEN a gap with `needs_more_context: True` and `context_retry_count < 1`
- WHEN `route_after_auditor()` evaluates
- THEN it returns `"retrieve_legal"` (routes back to Retriever)

#### Scenario: String sentinel no longer accepted
- GIVEN old code path checking `g.id == "needs_more_context"`
- WHEN tests run post-migration
- THEN that code path does NOT exist in `route_after_auditor()`

