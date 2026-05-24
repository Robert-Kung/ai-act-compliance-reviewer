## ADDED Requirements

### Requirement: English-Normalised Feature Names
The Analyzer SHALL produce `name` and `description` fields in English regardless of the input document language, preserving the original-language name in a separate `original_name` field.

#### Scenario: Chinese input produces English name with original preserved
- **GIVEN** a document chunk written in Traditional Chinese containing "生物特徵識別系統"
- **WHEN** the Analyzer extracts features
- **THEN** the resulting `SystemFeature.name` is an English string such as "Biometric Identification System"
- **AND** `SystemFeature.original_name = "生物特徵識別系統"`

#### Scenario: English input preserves verbatim name in both fields
- **GIVEN** a document chunk in English containing "Voice Recognition Module"
- **WHEN** the Analyzer extracts features
- **THEN** `SystemFeature.name = "Voice Recognition Module"`
- **AND** `SystemFeature.original_name = "Voice Recognition Module"`

#### Scenario: Mixed-language input still normalises name
- **GIVEN** a chunk with "情緒感知子系統 (Emotion Perception Subsystem)"
- **WHEN** the Analyzer extracts features
- **THEN** `SystemFeature.name = "Emotion Perception Subsystem"`
- **AND** `SystemFeature.original_name = "情緒感知子系統 (Emotion Perception Subsystem)"`

---

### Requirement: Structured Legal Concept and Actor Output
The Analyzer SHALL output two structured arrays per feature: `legal_concepts` (from a fixed enumeration) and `triggered_actors` (from a fixed enumeration).

#### Scenario: Concepts drawn from fixed enumeration
- **WHEN** the Analyzer outputs a feature
- **THEN** every element in `legal_concepts` is a member of the enumeration declared in the prompt's TAXONOMY_CONFIG (e.g., "Biometric Identification", "Emotion Recognition", "Remote Biometric Identification")
- **AND** unknown concepts are filtered out by the parser (silent skip + log)

#### Scenario: Actors drawn from fixed enumeration
- **WHEN** the Analyzer outputs a feature
- **THEN** every element in `triggered_actors` is a member of `{"provider", "deployer", "user", "authority"}`
- **AND** unknown actors are filtered out by the parser

#### Scenario: Empty arrays are valid
- **GIVEN** a feature with no clear legal concept or actor trigger
- **WHEN** the Analyzer outputs the feature
- **THEN** `legal_concepts = []` and `triggered_actors = []` are valid outputs (NOT a parse failure)

---

## MODIFIED Requirements

### Requirement: SystemFeature TypedDict Schema
The `SystemFeature` TypedDict in `app/services/orchestrator.py` SHALL include the new fields `original_name`, `legal_concepts`, and `triggered_actors` in addition to the existing fields.

#### Scenario: TypedDict accepts all new fields
- **WHEN** an Analyzer-produced dict is assigned to a `SystemFeature` typed variable
- **THEN** the type-checker accepts dicts that include `original_name: str`, `legal_concepts: list[str]`, `triggered_actors: list[str]`
- **AND** older code that omits these fields still type-checks (fields default to empty / "")

#### Scenario: Backward compatibility during migration
- **GIVEN** persisted job state from before this change
- **WHEN** the new code loads the state via `JobStore.merge_state`
- **THEN** missing `original_name`, `legal_concepts`, `triggered_actors` fields are tolerated
- **AND** the Retriever treats them as `""` / `[]` for routing decisions (falls back to vector layer)
