# retriever-agent Specification

## Purpose
TBD - created by archiving change agent-flow-overhaul. Update Purpose after archive.
## Requirements
### Requirement: Legal Ontology Mapper
The system SHALL implement a `LegalOntologyMapper` that translates a feature's technical vocabulary into EU AI Act legal vocabulary before query generation.

#### Scenario: Tech term translated
- GIVEN a feature with `name` containing "llm" and `risk_domain = "general_purpose"`
- WHEN `LegalOntologyMapper._map_tech_terms(feature)` is called
- THEN it returns legal terms `["General Purpose AI", "GPAI", "foundation model", "Article 51"]`

#### Scenario: Voice without emotion not misclassified
- GIVEN a feature that is voice recognition only (no `emotion_recognition` in capabilities)
- WHEN the ontology mapper runs
- THEN "biometric categorisation" is NOT included in the returned terms
- AND "biometric categorisation" IS included only if `emotion_recognition` is in `capabilities`

#### Scenario: Unknown term returns empty list
- GIVEN a feature whose tech vocabulary has no entry in `legal_ontology.json`
- WHEN the mapper runs
- THEN it returns an empty list (no crash, graceful fallback)

---

### Requirement: Three-Type Query Generation
`_generate_queries()` MUST generate three distinct query types per feature, replacing the current single-query approach.

#### Scenario: Technical description query
- WHEN generating queries for a feature
- THEN query type 1 is a natural language description of the feature's function (existing behavior, preserved)

#### Scenario: Legal vocabulary query
- WHEN generating queries for a feature with ontology mappings
- THEN query type 2 uses EU AI Act vocabulary (e.g., "Article 13 transparency obligation information AI system providers")

#### Scenario: Domain-specific query
- WHEN generating queries for a feature with `annex_iii_ref = "III.4.1"`
- THEN query type 3 includes the Annex reference (e.g., "Annex III 4.1 employment AI requirements")

#### Scenario: Query count bounded
- GIVEN a feature with many ontology mappings
- WHEN queries are generated
- THEN at most 3 queries are produced per feature (one per type)

---

### Requirement: RRF-Compatible Search Parameters
`hybrid_search()` MUST use Qdrant search parameters compatible with RRF fused score ranges.

#### Scenario: top_k replaces score_threshold
- WHEN `hybrid_search()` is called
- THEN it uses `top_k=20` (not `score_threshold=0.40` which returns zero results for RRF)
- AND `min_score=0.005` is used as a floor filter (not a threshold)

#### Scenario: RRF score range respected
- GIVEN a Qdrant collection with 756 chunks using RRF fusion
- WHEN hybrid search returns results
- THEN all returned scores are in range [0, 0.017] (RRF max ≈ 1/(60+1))
- AND no result is filtered out by a `score_threshold=0.40` gate

---

### Requirement: Per-Feature Chunk Attribution
The Retriever MUST store retrieval results as a dict keyed by feature name, not a flat list.

#### Scenario: Dict structure returned
- WHEN `retrieve_legal()` completes
- THEN `ComplianceState.retrieval_results` is `dict[str, list[LegalChunk]]`
- AND each key is a `feature.name` from the features list

#### Scenario: Each feature gets its own chunks
- GIVEN features `["Recruitment Screener", "Emotion Detector"]`
- WHEN retrieval runs
- THEN `retrieval_results["Recruitment Screener"]` contains chunks relevant to recruitment law
- AND `retrieval_results["Emotion Detector"]` contains chunks relevant to biometric/emotion law
- AND the two sets may overlap but are stored separately

---

### Requirement: Domain Coverage Check and FALLBACK_QUERIES
Inside `retrieve_legal()`, after initial retrieval, the system MUST check that all required articles for the detected `risk_domain` are present.

#### Scenario: Required article present — no re-query
- GIVEN `risk_domain = "employment"` requiring `["art-13", "art-22", "annex-iii-4"]`
- WHEN all three are found in retrieved chunks
- THEN no re-query fires and coverage check passes

#### Scenario: Missing article triggers fallback query
- GIVEN `art-22` is absent from retrieved chunks for an employment feature
- WHEN coverage check runs
- THEN `FALLBACK_QUERIES["art-22"]` is used to fire a targeted re-query
- AND this re-query loop runs internally inside `retrieve_legal()`, NOT via LangGraph routing

#### Scenario: 100% recall target for required articles
- GIVEN a high-risk feature with all required articles in the knowledge base
- WHEN coverage check + fallback queries complete
- THEN all required articles appear in the final retrieved set for that feature

---

### Requirement: Hard-Fail for Empty Retrieval on High-Risk Features
The system MUST refuse to audit high-risk features without legal text support.

#### Scenario: Qdrant connection failure
- WHEN Qdrant is unreachable at query time
- THEN `job.status` is set to `FAILED` immediately
- AND no Auditor call is made

#### Scenario: Zero matches after 3 retries for Annex III feature
- GIVEN `risk_domain` is in Annex III (not `general_purpose`)
- WHEN all 3 query attempts return 0 chunks for that feature
- THEN `job.status` is set to `FAILED`
- AND the failure message states which domain and feature could not be retrieved

#### Scenario: Zero matches for general_purpose — soft warn
- GIVEN `risk_domain = "general_purpose"` and retrieval returns 0 chunks
- WHEN the coverage check runs
- THEN the gap is tagged `legal_basis: "unverified — no legal sources retrieved"`
- AND the pipeline continues (no job failure)

#### Scenario: Auditor never runs with 0 chunks for high-risk feature
- GIVEN a high-risk feature exhausts all retries
- WHEN the pipeline evaluates next step
- THEN Auditor is NOT called for that feature
- AND the job fails rather than producing an unverified audit

