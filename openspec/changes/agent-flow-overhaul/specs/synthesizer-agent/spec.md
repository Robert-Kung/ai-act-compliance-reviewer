# Delta Spec: Synthesizer Agent

## ADDED Requirements

### Requirement: Executive Summary LLM Call
The Synthesizer MUST make a single LLM call to generate a ≤300-word executive compliance summary.

#### Scenario: Summary generated from confirmed and potential gaps
- GIVEN `confirmed` and `potential` gaps are available post-triage
- WHEN Synthesizer runs
- THEN it calls the LLM exactly once with all non-noise gaps as input
- AND the output is a prose executive summary of ≤300 words

#### Scenario: No new findings in summary
- WHEN the LLM produces the executive summary
- THEN the summary prompt hard-constrains: "Do NOT add any new compliance findings or legal citations"
- AND the summary only synthesizes and communicates existing gap findings

#### Scenario: De-duplicated technical recommendations
- GIVEN multiple gaps recommend the same technical remediation (e.g., "add model card")
- WHEN the summary is generated
- THEN that recommendation appears once, not N times

---

### Requirement: Domain-Sorted Gap List Output
The `GapReport` payload MUST present gaps sorted by `risk_domain` and `confidence_tier`.

#### Scenario: Annex III domains first in output
- WHEN `GapReport` is serialized
- THEN `confirmed` gaps in Annex III domains appear before `potential` gaps
- AND `general_purpose` gaps appear after all Annex III gaps

#### Scenario: Noise gaps absent from output
- WHEN `GapReport` is constructed
- THEN no gap with `confidence_tier = "noise"` is included in any section of the payload

---

### Requirement: Legal Disclaimer in Report
The `GapReport` API response and report header MUST include a legal disclaimer.

#### Scenario: Disclaimer in API payload
- WHEN `GapReport` is serialized to JSON
- THEN it contains a top-level field `disclaimer: "This report is for informational purposes only and does not constitute legal advice."`

#### Scenario: Disclaimer visible in frontend
- WHEN the frontend renders the report
- THEN the disclaimer text is visible at the top of the report view
- AND no layout changes to the existing SplitView are required (disclaimer is one additional line)

---

### Requirement: PDF Export
The frontend SHALL provide a PDF export button that generates a report PDF client-side.

#### Scenario: Export triggered
- WHEN the user clicks "Export PDF"
- THEN a PDF is generated using `jsPDF` or CSS `@media print`
- AND the PDF includes a watermark and timestamp

#### Scenario: No server-side PDF generation
- WHEN PDF export runs
- THEN no backend endpoint is called for PDF rendering
- AND the PDF is generated entirely in the browser

## MODIFIED Requirements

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
