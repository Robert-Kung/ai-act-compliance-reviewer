## ADDED Requirements

### Requirement: Risk Domain → Required Articles Mapping
The system SHALL maintain `backend/app/config/risk_domain_to_articles.json` mapping each Annex III high-risk domain (and `general_purpose`) to its required article IDs, concepts, and rationale.

#### Scenario: Schema validates against expected structure
- **WHEN** the file is loaded
- **THEN** every top-level key is a known risk_domain enum value
- **AND** each value object contains keys `required_articles: list[str]`, `concepts: list[str]`, `rationale: str`
- **AND** `annex_subpoints: list[str]` is optional but if present, every entry matches `^annex-[ivxlcdm]+-\d+$`

#### Scenario: Coverage acceptance
- **WHEN** the file is shipped
- **THEN** all 8 Annex III high-risk domains have non-empty `required_articles`
- **AND** each domain references at least 3 distinct articles

#### Scenario: Missing domain falls back to legacy file
- **GIVEN** the new file lacks a key for some `risk_domain`
- **WHEN** `metadata_store.required_articles(risk_domain)` is called
- **THEN** it falls back to reading the legacy `required_articles.json`
- **AND** `structlog.warning("metadata_legacy_fallback", risk_domain=...)` is emitted

---

### Requirement: Obligations Matrix
The system SHALL maintain `backend/app/config/obligations.json` providing article × actor → obligation entries used by the Auditor.

#### Scenario: Schema validates
- **WHEN** the file is loaded
- **THEN** every top-level key matches the pattern `^art-\d+$` (article id)
- **AND** each article's value is a dict whose keys are members of `{"provider", "deployer", "user", "authority"}`
- **AND** each actor's value is a list of `ObligationEntry` objects
- **AND** each `ObligationEntry` has the required fields `id: str`, `summary: str`, `source_text: str`
- **AND** optional fields `conditions: list[str]`, `verifies: list[str]` if present must be lists

#### Scenario: Coverage acceptance threshold
- **WHEN** the file is shipped
- **THEN** at least 30 articles have obligations defined for `provider` AND `deployer`
- **AND** the total entry count across the file is ≥ 60

#### Scenario: Obligation IDs are unique and stable
- **WHEN** the file is loaded and validated
- **THEN** every `ObligationEntry.id` is globally unique across the file
- **AND** the id pattern is `{article_id}-{actor_prefix}-{N}` (e.g., `art-13-p-1` for the first provider obligation under art-13)

---

### Requirement: Structured Legal Ontology v2
The system SHALL maintain `backend/app/config/legal_ontology.json` v2 with structured per-term entries replacing the ad-hoc flat mapping.

#### Scenario: v2 entries are structured
- **WHEN** the file is loaded
- **THEN** every `tech_to_legal` entry is an object with keys `legal_terms: list[str]`, `applicable_articles: list[str]`, `confidence: float`
- **AND** `annex_iii_subpoints: list[str]` is optional but if present, every entry matches `^annex-[ivxlcdm]+-\d+$`
- **AND** `confidence ∈ [0.0, 1.0]`

#### Scenario: v1 format fallback during migration
- **GIVEN** v2 file is missing or lacks a `tech_term` key
- **WHEN** `metadata_store.ontology_lookup(tech_term)` is called
- **THEN** it falls back to the legacy v1 file's `tech_to_legal` map
- **AND** the legacy entry (a `list[str]`) is wrapped as `{legal_terms: [...], applicable_articles: [], confidence: 0.5}` before return

---

### Requirement: Metadata Store Module
The system SHALL provide `backend/app/rag/metadata_store.py` as the single access point for all metadata files, with module-level caching.

#### Scenario: Files loaded once at module import
- **WHEN** the application starts and `metadata_store` is first imported
- **THEN** all three JSON files (`risk_domain_to_articles.json`, `obligations.json`, `legal_ontology.json`) are read once and cached
- **AND** subsequent queries do NOT re-read disk

#### Scenario: Public query API exposed
- **WHEN** other modules need metadata
- **THEN** they call `metadata_store.required_articles(risk_domain) -> set[str]`
- **OR** `metadata_store.obligations(article_id, actor) -> list[ObligationEntry]`
- **OR** `metadata_store.ontology_lookup(tech_term) -> OntologyEntry | None`
- **AND** they do NOT directly read the JSON files

#### Scenario: File reload for tests
- **WHEN** a test calls `metadata_store.reload()`
- **THEN** the in-memory cache is cleared and files are re-read on next query
- **AND** this method is for test use only (documented)
