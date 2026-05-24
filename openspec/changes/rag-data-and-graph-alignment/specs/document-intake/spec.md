## ADDED Requirements

### Requirement: Annex Subpoint Parsing
The ingestion pipeline SHALL split each `(:Annex)` element's text-level numbered subpoints into independent `LegalChunk`s with deterministic IDs.

#### Scenario: Annex III splits into 8 subpoints
- **GIVEN** the source XHTML contains `<div id="anx_III">` with text-level items `1. Biometrics`, `2. Critical infrastructure`, ..., `8. Administration of justice and democratic processes`
- **WHEN** ingestion runs
- **THEN** 8 chunks are produced with IDs `annex-iii-1` through `annex-iii-8`
- **AND** each chunk's `level = "annex_subpoint"` and `parent_id = "annex-iii"`

#### Scenario: Subpoint id naming is lowercase Roman + N
- **GIVEN** an Annex with Roman numeral `III` and subpoint number `1`
- **WHEN** the chunk_id is generated
- **THEN** the id is `annex-iii-1` (lowercase Roman, hyphen, decimal subpoint)
- **AND** the id matches the pattern `^annex-[ivxlcdm]+-\d+$`

#### Scenario: Annex without numbered subpoints falls through gracefully
- **GIVEN** an Annex whose text does not contain `^\s*\d+\.\s+` line headers
- **WHEN** ingestion runs
- **THEN** only the chapter-level chunk (e.g., `annex-i`) is produced
- **AND** `structlog.info("annex_no_subpoints", annex_id="annex-i")` is emitted (info, not warning)

---

### Requirement: Neo4j Encoding Integrity
All text written to Neo4j (title, text, summary fields) SHALL be valid UTF-8 with no surrogate codepoints.

#### Scenario: Em-dash and CJK characters survive Neo4j round-trip
- **GIVEN** a chunk title containing `"Annex III — High-risk AI systems"`
- **WHEN** ingestion writes to Neo4j and the title is read back
- **THEN** the returned string equals the input character-for-character
- **AND** no codepoint in the range `0xD800-0xDFFF` (surrogate range) is present

#### Scenario: Surrogate-containing input raises rather than silently persists
- **GIVEN** a string containing a lone surrogate codepoint (e.g., `0xDCE2`) before write
- **WHEN** the ingestion encoding-validation step runs
- **THEN** a `UnicodeEncodeError` is raised
- **AND** ingestion of that chunk fails fast with a clear error message (does NOT silently store corrupt data)

#### Scenario: Existing corrupt Neo4j data is detected
- **WHEN** a verification Cypher query scans for surrogate codepoints across all nodes
- **THEN** the query returns 0 matching nodes after a fresh re-ingest
- **AND** the verification is part of the post-ingest acceptance check

---

## MODIFIED Requirements

### Requirement: Knowledge Base Ingestion from EU AI Act XHTML
The `EUAIActIngestionPipeline.parse()` SHALL produce chunks at five levels: chapter, article, paragraph, definition, annex, **and annex_subpoint**.

#### Scenario: Five chunk levels produced
- **WHEN** ingestion parses the full EU AI Act XHTML
- **THEN** the resulting `chunks` list contains at least one chunk of each level: `chapter`, `article`, `paragraph`, `definition`, `annex`, `annex_subpoint`
- **AND** `annex_subpoint` count is ≥ 30 (Annex III alone contributes 8)

#### Scenario: Subpoint chunks are vector-indexed
- **WHEN** `store_vectors` runs after parse
- **THEN** every `annex_subpoint` chunk has a Qdrant point with both dense and BM25 sparse vectors
- **AND** `payload.level = "annex_subpoint"`
- **AND** `payload.parent_id` is the parent annex chunk_id
