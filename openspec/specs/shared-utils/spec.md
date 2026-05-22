# shared-utils Specification

## Purpose
TBD - created by archiving change multi-agent-quality. Update Purpose after archive.
## Requirements
### Requirement: Shared LLM JSON Parser
The system SHALL provide a shared `_parse_llm_json(content: str) -> Any | None` helper in `app/services/llm_utils.py` that strips markdown code fences and parses JSON, returning `None` on failure.

#### Scenario: Plain JSON input
- **WHEN** content is a valid JSON string without markdown fences
- **THEN** the helper returns the parsed Python object

#### Scenario: Markdown-fenced JSON input
- **WHEN** content wraps JSON in triple-backtick code fences (with or without `json` language hint)
- **THEN** the helper strips the fences and returns the parsed Python object

#### Scenario: Invalid JSON
- **WHEN** content cannot be parsed as JSON after fence stripping
- **THEN** the helper returns `None`

#### Scenario: Empty string
- **WHEN** content is an empty string
- **THEN** the helper returns `None`

---

### Requirement: Shared Legal Reference Builder
The system SHALL provide a `_build_legal_reference(r: dict) -> LegalReference | None` private helper within `auditor.py` that constructs a `LegalReference` from a raw dict, filtering to known model fields.

#### Scenario: Valid reference dict
- **WHEN** `r` is a dict with valid `LegalReference` fields
- **THEN** the helper returns a `LegalReference` instance

#### Scenario: Dict with extra fields
- **WHEN** `r` contains fields not in `LegalReference.model_fields`
- **THEN** the helper filters unknown fields and returns a valid `LegalReference`

#### Scenario: Dict with missing required fields
- **WHEN** `r` is missing required Pydantic fields
- **THEN** the helper returns `None` (exception swallowed)

#### Scenario: Non-dict input
- **WHEN** `r` is not a dict
- **THEN** the helper returns `None`

---

### Requirement: Consolidated Domain Constants
The system SHALL define `_ANNEX_III_DOMAINS` exactly once in `app/constants.py`. All modules (analyzer, synthesizer, retriever) SHALL import from `app.constants`.

#### Scenario: Import from constants
- **WHEN** any agent module imports `_ANNEX_III_DOMAINS`
- **THEN** it imports from `app.constants`, not from the module itself

---

### Requirement: Named Concurrency Constants
The system SHALL define named constants for concurrent resource limits in `app/constants.py`:
- `MAX_CONCURRENT_LLM_CALLS = 5` — for LLM API semaphores (orchestrator, auditor)
- `MAX_CONCURRENT_RETRIEVAL_CALLS = 5` — for DB retrieval semaphores (retriever)

#### Scenario: LLM semaphore uses named constant
- **WHEN** orchestrator or auditor creates a semaphore for LLM calls
- **THEN** it uses `asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)`, not a magic number

#### Scenario: Retrieval semaphore uses named constant
- **WHEN** retriever creates a semaphore for Qdrant/Neo4j calls
- **THEN** it uses `asyncio.Semaphore(MAX_CONCURRENT_RETRIEVAL_CALLS)`, not a magic number

