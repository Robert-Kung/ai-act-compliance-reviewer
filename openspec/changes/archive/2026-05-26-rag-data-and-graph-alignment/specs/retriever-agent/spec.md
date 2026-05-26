## ADDED Requirements

### Requirement: Metadata-First Three-Layer Retrieval
The Legal Retriever SHALL execute three layers in order: (1) rule-based metadata lookup, (2) graph expansion, (3) vector rerank within the bounded candidate set.

#### Scenario: Rule layer derives baseline articles
- **GIVEN** a `SystemFeature` with `risk_domain = "biometrics"`
- **WHEN** retrieval starts
- **THEN** `metadata_store.required_articles("biometrics")` is called first
- **AND** the returned article IDs form the baseline candidate set
- **AND** no Qdrant call has happened yet

#### Scenario: Graph layer expands candidates from concepts and actors
- **GIVEN** a `SystemFeature` with `legal_concepts = ["Biometric Identification"]` and `triggered_actors = ["provider"]`
- **WHEN** the graph layer runs
- **THEN** `graph_retriever.articles_for_concept("Biometric Identification")` is called
- **AND** `graph_retriever.articles_for_actor("provider")` is called
- **AND** `graph_retriever.expand_from_articles(baseline ∪ concept ∪ actor, hops=1)` is called
- **AND** chunks whose underlying node has no `text` or `text` length < 20 are filtered out

#### Scenario: Vector rerank operates on bounded candidate set
- **GIVEN** the rule + graph layers produced a candidate set of N chunk IDs where N ≥ 5
- **WHEN** the vector layer runs
- **THEN** `vector_reranker.rerank(query, candidate_chunk_ids)` is called
- **AND** the Qdrant query carries a `filter(chunk_id IN candidate_ids)`
- **AND** the returned chunks are the top 15 by RRF score within the bounded set

#### Scenario: Fallback to full-KB vector when candidates are too few
- **GIVEN** the rule + graph layers produced fewer than 5 candidate chunks
- **WHEN** the retriever evaluates the candidate set
- **THEN** it falls back to the original full-KB `hybrid_search(query)` without the candidate filter
- **AND** `structlog.warning("retrieval_fallback_to_full_kb", feature_name=...)` is emitted

---

### Requirement: Chunk Selection Reason Tracking
Each retrieved chunk SHALL carry a `selection_reason` indicating which layer surfaced it.

#### Scenario: Rule-layer chunk tagged
- **WHEN** a chunk is included because its `chunk_id` ∈ `metadata_store.required_articles(risk_domain)`
- **THEN** the chunk's `selection_reason = "rule"`

#### Scenario: Graph-concept chunk tagged
- **WHEN** a chunk is included because its article was returned by `articles_for_concept`
- **THEN** the chunk's `selection_reason = "graph_concept"`

#### Scenario: Graph-actor chunk tagged
- **WHEN** a chunk is included because its article was returned by `articles_for_actor`
- **THEN** the chunk's `selection_reason = "graph_actor"`

#### Scenario: Graph-reference chunk tagged
- **WHEN** a chunk is included via `expand_from_articles` (i.e., reachable from a baseline article)
- **THEN** the chunk's `selection_reason = "graph_reference"`

#### Scenario: Vector rerank tagged
- **WHEN** a chunk surfaced only because vector rerank promoted it within the bounded set
- **THEN** the chunk's `selection_reason = "vector_rerank"`

---

## MODIFIED Requirements

### Requirement: Domain Coverage Check and FALLBACK_QUERIES
The Retriever SHALL use `metadata_store.required_articles(risk_domain)` as the source of required article IDs, derived from `risk_domain_to_articles.json` rather than the legacy `required_articles.json` hard-coded list.

#### Scenario: Required article present — no re-query
- **GIVEN** `risk_domain = "employment"` with `metadata_store.required_articles("employment") = {"art-13", "art-22", "annex-iii-4"}`
- **WHEN** all three are present after layers 1+2
- **THEN** no fallback re-query fires

#### Scenario: Missing required article triggers single targeted fallback
- **GIVEN** `art-22` is absent from the candidate set for an employment feature after layers 1+2
- **WHEN** the coverage check runs
- **THEN** a fallback vector query is fired specifically for `art-22`
- **AND** this fallback is bounded (does NOT loop forever)

#### Scenario: Legacy required_articles.json still loadable during migration
- **GIVEN** `risk_domain_to_articles.json` is missing a key for some `risk_domain`
- **WHEN** `metadata_store.required_articles` is called
- **THEN** it falls back to reading the legacy `required_articles.json` for that key
- **AND** `structlog.warning("metadata_legacy_fallback", risk_domain=...)` is emitted

---

### Requirement: Hard-Fail for Empty Retrieval on High-Risk Features
The system SHALL refuse to audit high-risk features only when ALL three layers AND the vector fallback return zero chunks (not when the legacy `required_articles.json` lists missing IDs).

#### Scenario: Zero matches after metadata + graph + vector fallback for Annex III feature
- **GIVEN** `risk_domain` is in Annex III (not `general_purpose`)
- **WHEN** rule layer, graph layer, AND the full-KB vector fallback all return 0 chunks for that feature
- **THEN** `RetrievalHardFailError` is raised with the domain and feature name

#### Scenario: Required articles missing but other chunks retrieved — soft warn instead of hard fail
- **GIVEN** a high-risk feature where the candidate set has 8 chunks but none of the required article IDs are present
- **WHEN** the coverage check runs after fallback queries
- **THEN** the gap is tagged with `legal_basis_quality: "partial"` (NOT hard-failed)
- **AND** Auditor still runs with the available chunks
