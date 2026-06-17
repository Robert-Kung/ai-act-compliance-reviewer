# synthesizer-agent Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: Synthesizer Output — domain_breakdown Added
The existing `GapReport` JSON structure SHALL be extended with domain breakdown and emergent risks sections.

#### Scenario: domain_breakdown field present
- WHEN `GapReport` is produced
- THEN it contains `domain_breakdown: dict[str, int]` mapping each `risk_domain` to its gap count

#### Scenario: emergent_risks section present
- WHEN Topology Auditor produced emergent risks
- THEN `GapReport.emergent_risks` contains those gaps with `emergent_risk: True`
- AND they are also included in the main `gaps` list

#### Scenario: verified_references flag present
- WHEN `GapReport` is produced
- THEN each `LegalReference` within each gap has a `verified: bool` field
- AND all references passed `validate_references()` have `verified: True`

### Requirement: Locale-Targeted Report Generation
The synthesizer SHALL accept a target locale (`en` or `zh-Hant`) supplied with the analysis
request and SHALL produce all human-readable report content — each gap's `title`,
`description`, `suggestion`, and the `executive_summary` — written in that locale. The
resulting `GapReport` SHALL record the locale it was generated in via a `language` field.

#### Scenario: Report generated in the requested locale
- **WHEN** an analysis request supplies target locale `zh-Hant`
- **THEN** the report's human-readable fields are written in Traditional Chinese and `language` is `zh-Hant`

#### Scenario: Language recorded on the report
- **WHEN** a report is produced
- **THEN** its `language` field equals the locale that was requested

### Requirement: On-Demand Report Translation
A translator SHALL produce a translated copy of a finished `GapReport` into a target locale,
translating only the human-readable fields (`title`, `description`, `suggestion`,
`executive_summary`) and preserving `id`, `severity`, `tags`, `confidence`, `references`, and
all `node_id` values unchanged. `LegalReference.text` excerpts SHALL NOT be translated. The
translated copy SHALL set `machine_translated` true and `source_language` to the original locale.

#### Scenario: Translate to the other locale
- **WHEN** a report generated in `en` is translated to `zh-Hant`
- **THEN** the copy's human-readable fields are in Traditional Chinese, structural fields are unchanged, `machine_translated` is true, and `source_language` is `en`

#### Scenario: Legal excerpts preserved
- **WHEN** a report is translated
- **THEN** every `references.text` excerpt is byte-for-byte unchanged

### Requirement: Term-Consistent Translation
The translator SHALL keep legal terminology consistent across all gaps in a single report,
so the same source term maps to the same target term throughout.

#### Scenario: Consistent severity terminology
- **WHEN** multiple gaps reference the same legal term and the report is translated
- **THEN** that term is rendered identically in every gap of the translated copy

### Requirement: Translation Failure Does Not Corrupt The Report
The system SHALL NOT return a partial or malformed report when translation fails or returns
content that does not validate against the report model; it SHALL fall back to the original
report and signal that translation was unavailable.

#### Scenario: Malformed translation output
- **WHEN** the translator returns output that fails report-model validation
- **THEN** the original (untranslated) report is returned and the failure is logged

