## 1. Phase 0 — Schema + Taxonomy (foundation, do first)

- [x] 1.1 Create `backend/app/config/legal_taxonomy.json` with Annex III 8 domains + Article 50 capabilities definitions
- [x] 1.2 Create `backend/app/config/legal_ontology.json` with 20+ tech-term → EU AI Act vocabulary mappings (include voice/emotion distinction)
- [x] 1.3 Create `backend/app/config/required_articles.json` with domain → required article node ID mapping
- [x] 1.4 Update `SystemFeature` TypedDict: add `risk_domain`, `capabilities`, `annex_iii_ref`, `article_50_applies`, `source_section`, `header_path`, `raw_text_hash`
- [x] 1.5 Update `ComplianceGap` Pydantic model: add `needs_more_context: bool = False`, `confidence_tier: Literal["confirmed","potential","noise"]`, `verified_references: bool`, `emergent_risk: bool = False`
- [x] 1.6 Update `ComplianceState` TypedDict: add `intended_purpose: str`, change `retrieval_results` to `dict[str, list[LegalChunk]]`, rename `retriever_retries` → `context_retry_count`
- [x] 1.7 Update `route_after_auditor()`: replace `g.id == "needs_more_context"` with `any(g.needs_more_context for g in gaps)`
- [x] 1.8 Update `route_after_retriever()`: replace all references to `retriever_retries` with `context_retry_count`
- [x] 1.9 Fix `test_orchestrator.py` regressions: update string-sentinel check and `retriever_retries` key references

## 2. Phase 1 — Document Intake

- [x] 2.1 Add pre-flight check in `documents.py`: `len(extracted_text) < 200` → HTTP 422 with message "No readable text found. Scanned PDFs require OCR preprocessing."
- [x] 2.2 Select PDF layout parser library (pdfminer.six vs pymupdf vs unstructured) — benchmark on EU architecture docs, choose before implementing T2.3
- [x] 2.3 Implement `StructureAwareChunker`: Markdown `MarkdownHeaderTextSplitter` + PDF paragraph splitter + plain text fixed-size fallback (1500 chars, 200 overlap)
- [x] 2.4 Implement context enrichment: prefix each chunk with `[Document: <filename>] [Section: <header_path>]` before Analyzer dispatch
- [x] 2.5 Wire `asyncio.gather` + `asyncio.Semaphore(5)` for parallel Analyzer calls inside `analyze_system()` LangGraph node
- [x] 2.6 Implement Reduce phase inside `analyze_system()`: merge + dedup `SystemFeature` by `(name, risk_domain)`, attach provenance, set `intended_purpose` in state
- [x] 2.7 Implement Schema Validator post-reduce: remap unknown `risk_domain` values to `general_purpose` with warning log
- [x] 2.8 Write tests: pre-flight check (422 path + pass path), StructureAwareChunker (MD headers, PDF, fallback), Reduce dedup, Schema Validator remapping

## 3. Phase 2 — Analyzer Rewrite

- [x] 3.1 Rewrite Analyzer system prompt: focus on "Intended Purpose" not tech-type; instruct use of `<TAXONOMY_CONFIG>` enum values only
- [x] 3.2 Implement dynamic taxonomy injection: load `legal_taxonomy.json` and inject as `<TAXONOMY_CONFIG>` block into Analyzer prompt at runtime
- [x] 3.3 Rewrite `_extract_features()` to output two-axis schema: `risk_domain`, `capabilities`, `annex_iii_ref`, `article_50_applies`
- [x] 3.4 Add Orchestrator priority sort after Reduce: Annex III domains first → general_purpose with capabilities → general_purpose without
- [x] 3.5 Write tests: Analyzer two-axis output schema validation, intended_purpose extraction, priority sort order

## 4. Phase 3 — Retriever Rewrite

- [x] 4.1 Implement `LegalOntologyMapper._map_tech_terms(feature)` using `legal_ontology.json` (include voice-only vs voice+emotion distinction)
- [x] 4.2 Rewrite `_generate_queries()`: 3 query types per feature (technical description, legal vocabulary via ontology, domain-specific via `annex_iii_ref`)
- [x] 4.3 Replace `top_k=5, score_threshold` with `top_k=20, min_score=0.005` in `hybrid_search()` (RRF score range fix)
- [x] 4.4 Change `retrieve_legal()` return structure: store results per feature as `dict[str, list[LegalChunk]]` in `ComplianceState.retrieval_results`
- [x] 4.5 Implement domain coverage check: after retrieval, compare retrieved `node_id`s against `required_articles.json` for the feature's `risk_domain`
- [x] 4.6 Implement FALLBACK_QUERIES local loop inside `retrieve_legal()`: targeted re-query for each missing required article (max 3 attempts, local — NOT via LangGraph routing)
- [x] 4.7 Implement hard-fail logic: Qdrant connection failure → job FAILED immediately; Annex III feature with 0 chunks after 3 retries → job FAILED
- [x] 4.8 Implement soft-warn for general_purpose zero results: tag gap with `legal_basis: "unverified — no legal sources retrieved"`
- [x] 4.9 Write tests: LegalOntologyMapper (known terms, unknown terms, voice distinction), query generation (3 types), coverage check trigger, hard-fail path, soft-warn path
- [ ] 4.10 (Non-blocking calibration) Evaluate `min_score=0.005` against 10-query test set — adjust if recall for required articles drops below 90%

## 5. Phase 4 — Auditor Rewrite

- [x] 5.1 Rewrite Auditor system prompt: closed-book constraint (`<Retrieved_Context>` only), `needs_more_context: true` instruction when insufficient legal basis
- [x] 5.2 Implement Micro-Audit result compression: compress each per-feature result to `(name, risk_domain, capabilities, severity, one_line_finding)` tuple
- [x] 5.3 Implement Two-Pass Audit in `audit_compliance()`: Micro-Audit via `asyncio.gather` + `asyncio.Semaphore(5)` (each call gets `retrieval_results[feature.name]`), then sequential Topology Auditor call
- [x] 5.4 Implement Topology Auditor LLM call: input compressed summaries + `intended_purpose`, output `emergent_risks[]` with `emergent_risk: True`
- [x] 5.5 Implement `validate_references()`: check every `gap.references[].node_id` against retrieved chunks; raise `HallucinationError` for unknown IDs; discard affected gaps
- [x] 5.6 Implement confidence tier assignment: classify into `confirmed/potential/noise` based on `confidence` value, filter `noise` before Synthesizer
- [x] 5.7 Merge `emergent_risks[]` from Topology Auditor into `ComplianceState.compliance_gaps`
- [x] 5.8 Write tests: `validate_references()` (valid ref, hallucinated ref, empty refs, multi-gap), Two-Pass execution order, confidence tier filtering, emergent risk merge

## 6. Phase 5 — Synthesizer + Report

- [x] 6.1 Add single LLM call in Synthesizer for ≤300-word executive summary (strict prompt: no new findings, de-duplicate recommendations)
- [x] 6.2 Add domain-sorted gap list: sort by `risk_domain` (Annex III first) then `confidence_tier` (`confirmed` before `potential`)
- [x] 6.3 Add `disclaimer` field to `GapReport`: `"This report is for informational purposes only and does not constitute legal advice."`
- [x] 6.4 Add `domain_breakdown: dict[str, int]` and `emergent_risks[]` sections to `GapReport` payload
- [ ] 6.5 Add PDF export button to frontend: client-side only using `jsPDF` or CSS `@media print`, with watermark and ISO 8601 timestamp
- [x] 6.6 Write tests: executive summary LLM call (no new citations constraint), gap sort order, disclaimer presence in payload

## 7. Phase 6 — Observability + Error Recovery

- [x] 7.1 Add `structlog.info("agent_completed", ...)` span to each Agent with fields: `agent`, `job_id`, `duration_ms`, `llm_calls`, `tokens_in`, `tokens_out`, `retrieval_count`, `retry_count`
- [x] 7.2 Upgrade WebSocket `AgentMessage` DONE payloads: add `duration_ms` and `tokens_used` fields
- [x] 7.3 Update frontend `AgentTrail.tsx`: display `duration_ms` next to agent name when present
- [x] 7.4 Implement classified retry strategy: retryable errors (`RateLimitError`, `APITimeoutError`, `TransientNetworkError`) → exponential backoff 1s→2s→4s max 3 retries; non-retryable (`MalformedJSONResponse`, `APIQuotaExceeded`, `HallucinationError`, `QdrantConnectionError` for high-risk) → fail fast
- [x] 7.5 Fix `AgentTrail.tsx` ERROR state: stop spinner, display error badge, show `detail` text from message
- [x] 7.6 Write tests: retry backoff for RateLimitError, fail-fast for MalformedJSONResponse, AgentTrail ERROR rendering
