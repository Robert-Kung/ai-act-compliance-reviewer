# Delta Spec: Analyzer Agent

## MODIFIED Requirements

### Requirement: Analyzer System Prompt — Intended Purpose Focus
The Analyzer system prompt MUST be rewritten to extract `intended_purpose` and map features to EU AI Act legal categories, replacing the current tech-type extraction approach.

#### Scenario: Intended purpose extracted
- GIVEN a document section describing a recruitment screening system
- WHEN the Analyzer processes it
- THEN `intended_purpose` is a human-readable string (e.g., "Automated CV scoring for hiring decisions affecting job applicants")
- AND it describes who the system ultimately affects, not just what technology it uses

#### Scenario: Two-axis taxonomy output
- GIVEN a system section describing a voice assistant with emotion detection
- WHEN the Analyzer processes it
- THEN `SystemFeature.risk_domain` is `"biometrics"` (Annex III domain)
- AND `SystemFeature.capabilities` includes `"emotion_recognition"` and `"human_interaction"`
- AND `article_50_applies` is `True`

#### Scenario: Taxonomy injected from config
- WHEN the Analyzer prompt is constructed
- THEN `legal_taxonomy.json` content is injected as `<TAXONOMY_CONFIG>` block
- AND the prompt instructs the LLM to use ONLY the enum values from that config

#### Scenario: No hallucinated domains
- GIVEN a feature that does not match any Annex III domain
- WHEN the Analyzer processes it
- THEN `risk_domain` is `"general_purpose"` (not an invented string)

---

### Requirement: Analyzer Output — annex_iii_ref Field
When a feature maps to a high-risk Annex III domain, the Analyzer MUST output a direct legal citation reference.

#### Scenario: Employment domain citation
- GIVEN a hiring-related AI feature
- WHEN Analyzer outputs the `SystemFeature`
- THEN `annex_iii_ref` is `"III.4.1"` (Annex III point 4, recruitment management)

#### Scenario: General purpose has no citation
- GIVEN a feature with `risk_domain = "general_purpose"`
- WHEN Analyzer outputs the `SystemFeature`
- THEN `annex_iii_ref` is an empty string `""`

---

### Requirement: Orchestrator Priority Sort
After the Reduce phase, the Orchestrator MUST sort the merged `SystemFeature` list before passing to the Retriever.

#### Scenario: Annex III features first
- GIVEN a list containing employment, general_purpose, and biometrics features
- WHEN the Orchestrator sorts
- THEN employment and biometrics features appear before general_purpose features

#### Scenario: General purpose with capabilities second
- GIVEN general_purpose features, some with capabilities and some without
- WHEN sorted
- THEN features with non-empty `capabilities` appear before features with empty `capabilities`

#### Scenario: Sort is deterministic
- GIVEN the same feature list
- WHEN sorted twice
- THEN the result is identical (stable sort)

## ADDED Requirements

### Requirement: Stateless Per-Chunk Analyzer Role
The Analyzer MUST operate as a stateless single-chunk feature extractor. It SHALL NOT receive the full document or maintain state across chunks.

#### Scenario: Single chunk input
- WHEN Analyzer is called for one chunk
- THEN it receives only that enriched chunk's text (not the full document)
- AND outputs `list[SystemFeature]` for AI components found in that chunk

#### Scenario: Empty chunk output valid
- WHEN a chunk contains no AI-related content (e.g., a legal preamble section)
- THEN Analyzer returns an empty list `[]`
- AND the Reduce phase handles the empty contribution gracefully
