# document-intake Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: Pre-Flight Text Length Check
`documents.py` SHALL reject documents with fewer than 200 extractable characters before any pipeline work begins.

#### Scenario: Empty PDF rejected
- WHEN a scanned PDF with no text layer is uploaded
- THEN `_extract_text()` returns a string shorter than 200 chars
- AND the endpoint returns HTTP 422 with body `{"detail": "No readable text found. Scanned PDFs require OCR preprocessing."}`
- AND no LangGraph job is created

#### Scenario: Valid document accepted
- WHEN a document yields 200+ characters of extractable text
- THEN the pre-flight check passes and job creation proceeds normally

#### Scenario: Short but valid document
- WHEN a document has exactly 200 characters
- THEN the pre-flight check passes (boundary is exclusive: `< 200` fails, `>= 200` passes)

---

### Requirement: Structure-Aware Chunker
The system SHALL implement a `StructureAwareChunker` class that splits documents into semantically coherent chunks while preserving section header context.

#### Scenario: Markdown header splitting
- GIVEN a Markdown document with `##` and `###` headers
- WHEN `StructureAwareChunker.split(text, filename)` is called
- THEN it splits at header boundaries using `MarkdownHeaderTextSplitter`
- AND each chunk's `header_path` contains the ancestor headers (e.g., `"## Architecture > ### AI Components"`)

#### Scenario: PDF paragraph splitting
- GIVEN a PDF document
- WHEN `StructureAwareChunker.split(text, filename)` is called
- THEN it splits at paragraph boundaries detected by the layout parser
- AND preserves page number in `source_section` metadata

#### Scenario: TXT/MD without headers falls back to fixed-size
- GIVEN a plain text document without header markers
- WHEN `StructureAwareChunker.split(text, filename)` is called
- THEN it falls back to fixed-size chunking (1500 chars, 200 overlap)
- AND each chunk gets `header_path: ""`

#### Scenario: Minimum chunk count
- GIVEN a 10,000-word document
- WHEN chunking completes
- THEN at least 3 chunks are produced

---

### Requirement: Context Enrichment Per Chunk
Before Analyzer processing, each chunk MUST be enriched with document-level context to prevent the Analyzer from losing sight of the overall system.

#### Scenario: Title and goal injected
- WHEN a chunk is prepared for Analyzer
- THEN it is prefixed with a header block: `[Document: <filename>] [Section: <header_path>]`
- AND the enriched chunk is passed to the Analyzer (not the raw chunk)

#### Scenario: Enrichment is non-destructive
- WHEN enrichment is applied
- THEN the original chunk text is preserved unchanged after the header prefix
- AND `raw_text_hash` is computed from the original chunk text (before enrichment)

---

### Requirement: Map-Reduce Parallel Analyzer Dispatch
Inside the `analyze_system()` LangGraph node, chunks MUST be dispatched to the Analyzer in parallel using `asyncio.gather` with a semaphore.

#### Scenario: Parallel calls with semaphore
- GIVEN 10 chunks from a large document
- WHEN `analyze_system()` runs
- THEN all 10 Analyzer calls are dispatched via `asyncio.gather`
- AND no more than 5 calls run concurrently (enforced by `asyncio.Semaphore(5)`)

#### Scenario: LangGraph interface unchanged
- WHEN `analyze_system()` is called by LangGraph
- THEN it still receives `ComplianceState.document_text: str` as input
- AND the chunking + parallel dispatch happens entirely inside the node function

---

### Requirement: Reduce Phase — Merge and Dedup Features
After all parallel Analyzer calls complete, the Reduce phase MUST merge per-chunk `SystemFeature` lists into a single deduplicated list.

#### Scenario: Dedup by name + risk_domain
- GIVEN two chunks that both describe the same "Speech Recognition Module"
- WHEN the Reduce phase runs
- THEN exactly one `SystemFeature` with `name="Speech Recognition Module"` appears in the merged list
- AND its `capabilities` array is the union of both chunks' capabilities

#### Scenario: Provenance attached
- WHEN Reduce produces the final `SystemFeature`
- THEN `source_section` and `header_path` reference the first chunk where the feature appeared
- AND `raw_text_hash` is the hash of that chunk's original text

#### Scenario: intended_purpose extracted
- WHEN the Reduce phase completes
- THEN `ComplianceState.intended_purpose` is set to the Analyzer's extracted intended purpose
- AND if multiple chunks yield different intended purpose strings, the last non-empty value wins

---

### Requirement: Schema Validator Post-Reduce
After the Reduce phase, before features reach the Retriever, each `SystemFeature.risk_domain` MUST be validated against the legal taxonomy.

#### Scenario: Valid domain passes
- WHEN `risk_domain` is `"employment"` (a known Annex III domain)
- THEN the feature passes validation and proceeds

#### Scenario: Invalid domain rejected
- WHEN LLM output sets `risk_domain` to an unrecognized string (e.g., `"finance"`)
- THEN it is remapped to `"general_purpose"` with a warning log
- AND does NOT raise an exception (graceful fallback, not hard fail)

