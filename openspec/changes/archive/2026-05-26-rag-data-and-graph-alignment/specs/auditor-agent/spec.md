## ADDED Requirements

### Requirement: Obligation-Based Gap Analysis Input
The Compliance Auditor SHALL receive a list of `ObligationEntry` objects (derived from `obligations.json`) as primary input, in addition to the retrieved chunks. Each gap SHALL cite at least one `obligation_id`.

#### Scenario: Obligations assembled from retrieval results
- **GIVEN** the Retriever returned chunks for articles `{art-13, art-26}` and the feature has `triggered_actors = ["deployer"]`
- **WHEN** the Auditor prepares its input
- **THEN** `obligations_to_check` contains all entries from `obligations.json["art-13"]["deployer"]` and `obligations.json["art-26"]["deployer"]`
- **AND** the entries' `summary` + `source_text` + `conditions` are passed into the LLM prompt

#### Scenario: Each gap cites obligation entries
- **WHEN** the Auditor outputs a `ComplianceGap`
- **THEN** the gap object includes `obligation_ids: list[str]` with at least one entry id (e.g., `"art-13-p-1"`)
- **AND** the synthesizer report exposes these ids alongside the existing `references` field

#### Scenario: Missing obligation entry falls back to article text
- **GIVEN** the Retriever surfaced article `art-99` but `obligations.json` has no entry for `art-99 × provider`
- **WHEN** the Auditor prepares input for a feature with `triggered_actors = ["provider"]`
- **THEN** a placeholder `ObligationEntry` is created with `summary` = article's first paragraph text
- **AND** `obligation_id = "art-99-fallback"`
- **AND** `structlog.warning("auditor_obligation_fallback", article_id="art-99", actor="provider")` is emitted

---

### Requirement: Auditor Prompt Receives Structured Obligations
The Auditor LLM prompt SHALL present obligations as a structured list (one block per entry) rather than concatenated chunk text.

#### Scenario: Prompt structure shows obligation entries
- **WHEN** the Auditor calls the LLM
- **THEN** the prompt contains, for each obligation:
  - `## Obligation {id}`
  - `**Summary**: {summary}`
  - `**Source**: {source_text}`
  - `**Conditions**: {conditions}`
- **AND** the LLM is instructed to evaluate the document against each obligation individually

#### Scenario: Gap output references obligations not full chunks
- **WHEN** the LLM responds
- **THEN** each gap entry's `description` field references obligations by id (e.g., "The document does not satisfy obligation art-13-p-1")
- **AND** raw chunk text is NOT pasted into the gap description
