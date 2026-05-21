# Delta Spec: Schema Updates (Phase 0 Foundation)

## ADDED Requirements

### Requirement: Legal Taxonomy Config File
The system SHALL provide `backend/app/config/legal_taxonomy.json` containing the EU AI Act Annex III 8 high-risk domains and Article 50 capabilities as a versioned config file.

#### Scenario: Annex III domains present
- WHEN the taxonomy file is loaded
- THEN it contains all 8 `risk_domain` values: `biometrics`, `critical_infrastructure`, `education`, `employment`, `essential_services`, `law_enforcement`, `migration_border`, `justice_democracy` plus `general_purpose`

#### Scenario: Article 50 capabilities present
- WHEN the taxonomy file is loaded
- THEN it contains `capabilities` definitions: `human_interaction`, `synthetic_generation`, `emotion_recognition`

---

### Requirement: Legal Ontology Config File
The system SHALL provide `backend/app/config/legal_ontology.json` mapping technical vocabulary to EU AI Act legal vocabulary for query translation.

#### Scenario: Tech term mapping lookup
- WHEN a feature has `name` containing "llm" or "language model"
- THEN the ontology returns legal terms including "General Purpose AI", "GPAI", "Article 51"

#### Scenario: Voice/biometric distinction
- WHEN a feature is voice recognition only (no emotion detection)
- THEN it does NOT map to "biometric categorisation" terms
- AND only maps when the feature also has `emotion_recognition` capability

#### Scenario: Minimum coverage
- WHEN the ontology file is loaded
- THEN it contains at least 20 tech-term-to-legal-vocabulary mappings

---

### Requirement: Required Articles Config File
The system SHALL provide `backend/app/config/required_articles.json` mapping each `risk_domain` to the list of EU AI Act article node IDs that MUST be retrieved for that domain.

#### Scenario: Employment domain coverage
- WHEN `risk_domain` is `employment`
- THEN required articles include `art-13`, `art-22`, and `annex-iii-4`

#### Scenario: Biometrics domain coverage
- WHEN `risk_domain` is `biometrics`
- THEN required articles include `art-5`, `art-10`, and `annex-iii-1`

#### Scenario: General purpose domain
- WHEN `risk_domain` is `general_purpose`
- THEN the required articles list is empty (no mandatory coverage check)

---

### Requirement: SystemFeature Two-Axis Schema
The `SystemFeature` TypedDict in `backend/app/services/analyzer.py` SHALL include the two-axis compliance taxonomy fields.

#### Scenario: Annex III domain field present
- WHEN Analyzer returns a `SystemFeature`
- THEN `risk_domain` is one of the 9 valid values from `legal_taxonomy.json`
- AND `annex_iii_ref` is a string (e.g., `"III.4.1"`) or empty string

#### Scenario: Article 50 capabilities field
- WHEN Analyzer returns a `SystemFeature`
- THEN `capabilities` is a list, possibly empty
- AND `article_50_applies` is a boolean derived from whether `capabilities` is non-empty

#### Scenario: Provenance fields present
- WHEN Map-Reduce produces a `SystemFeature`
- THEN `source_section`, `header_path`, and `raw_text_hash` are all populated

---

### Requirement: ComplianceGap Extended Schema
The `ComplianceGap` Pydantic model in `backend/app/models/report.py` SHALL include structured fields for confidence tiers, reference verification, and retry signaling.

#### Scenario: Confidence tier field
- WHEN Auditor produces a `ComplianceGap`
- THEN `confidence_tier` is one of `"confirmed"`, `"potential"`, or `"noise"`

#### Scenario: Needs more context field
- WHEN Auditor cannot find sufficient legal basis for a feature
- THEN it returns a `ComplianceGap` with `needs_more_context: true`
- AND `route_after_auditor()` routes back to Retriever

#### Scenario: Old string sentinel removed
- WHEN `route_after_auditor()` checks for retry condition
- THEN it uses `any(g.needs_more_context for g in gaps)` — NOT `g.id == "needs_more_context"`

#### Scenario: Verified references field
- WHEN `validate_references()` runs
- THEN each `LegalReference` in `gap.references` has `verified: bool` set
- AND any reference with `node_id` not in retrieved chunks sets `verified: False`

#### Scenario: Emergent risk field
- WHEN Topology Auditor produces a gap
- THEN `emergent_risk: True` is set on that gap

---

### Requirement: ComplianceState Schema Updates
The `ComplianceState` TypedDict in `backend/app/services/orchestrator.py` SHALL reflect the overhaul changes.

#### Scenario: intended_purpose field
- WHEN Analyzer completes its Reduce phase
- THEN `ComplianceState.intended_purpose` is a non-empty string describing the system's intended purpose

#### Scenario: retrieval_results as dict
- WHEN Retriever completes
- THEN `ComplianceState.retrieval_results` is `dict[str, list[LegalChunk]]` mapping feature name to its chunks
- AND NOT a flat `list[LegalChunk]`

#### Scenario: context_retry_count replaces retriever_retries
- WHEN Auditor requests more context
- THEN `ComplianceState.context_retry_count` is incremented
- AND the field `retriever_retries` no longer exists in `ComplianceState`

## MODIFIED Requirements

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
