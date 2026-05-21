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

