# analyzer-agent Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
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

