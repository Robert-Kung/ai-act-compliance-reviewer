# Delta Spec: Auditor Agent

## ADDED Requirements

### Requirement: Two-Pass Audit Architecture
`audit_compliance()` in `auditor.py` MUST implement a two-pass design internally: Micro-Audit (parallel per-feature) followed by Topology Auditor (sequential, system-level). Both passes are implementation details inside the function — the LangGraph `audit` node topology is unchanged.

#### Scenario: Micro-Audit parallel execution
- GIVEN 5 features with retrieved chunks
- WHEN Micro-Audit runs
- THEN 5 Auditor LLM calls are dispatched via `asyncio.gather`
- AND each call receives exactly one feature + that feature's chunk subset from `retrieval_results[feature.name]`
- AND at most 5 calls run concurrently (enforced by `asyncio.Semaphore(5)`)

#### Scenario: Micro-Audit per-feature chunk isolation
- GIVEN `retrieval_results["Emotion Detector"]` contains biometric law chunks
- WHEN Micro-Audit runs for the Emotion Detector feature
- THEN the Auditor receives only `retrieval_results["Emotion Detector"]`
- AND NOT the chunks from other features

#### Scenario: Topology Auditor runs after Micro-Audit
- WHEN all Micro-Audit calls complete
- THEN Topology Auditor receives: compressed feature summary list + `intended_purpose`
- AND runs as a single sequential LLM call

#### Scenario: Single LangGraph node boundary
- WHEN `audit_compliance()` returns
- THEN `ComplianceState.compliance_gaps` contains the merged output of both passes
- AND the LangGraph graph has no new nodes or edges compared to pre-overhaul topology

---

### Requirement: Micro-Audit Result Compression
Before Topology Auditor input, each per-feature Micro-Audit result MUST be compressed to prevent context overflow.

#### Scenario: Compressed summary format
- WHEN a feature's Micro-Audit results are compressed
- THEN each entry is `(name, risk_domain, capabilities, severity, one_line_finding)`
- AND the compressed list does NOT include full gap descriptions or legal references

#### Scenario: Context limit protection
- GIVEN 20 features with multi-gap audit results
- WHEN compressed summaries are assembled for Topology Auditor
- THEN the total input is within the LLM context limit (≤ 16k tokens)

---

### Requirement: Topology Auditor — Emergent Risk Detection
The Topology Auditor MUST identify system-level compliance risks that are invisible at the individual feature level.

#### Scenario: Voice + emotion detection → biometric transparency
- GIVEN features include both a voice interaction component and an emotion recognition component
- WHEN Topology Auditor processes the compressed summary
- THEN it outputs a gap with `emergent_risk: True` citing Article 50 transparency obligations
- AND `risk_domain` is `"biometrics"`

#### Scenario: No emergent risk when features are independent
- GIVEN features are all independent data processing modules with no combination effect
- WHEN Topology Auditor runs
- THEN `emergent_risks[]` is empty

#### Scenario: Emergent risks merged into final gap list
- WHEN Topology Auditor produces `emergent_risks[]`
- THEN these gaps are appended to `ComplianceState.compliance_gaps`
- AND each has `emergent_risk: True`

---

### Requirement: Closed-Book Auditor Prompt Constraint
The Auditor system prompt MUST strictly limit the LLM to citing only legal provisions present in the `<Retrieved_Context>` block.

#### Scenario: Auditor cites only retrieved text
- GIVEN the retrieved chunks contain only Articles 13 and 22
- WHEN Auditor produces gaps
- THEN all `gap.references[].node_id` values are from the retrieved chunks
- AND no reference to Article 50 or other articles appears (unless present in context)

#### Scenario: needs_more_context when insufficient law found
- GIVEN retrieved chunks do not cover the feature's risk domain adequately
- WHEN Auditor determines it cannot produce a defensible finding
- THEN it returns a gap with `needs_more_context: True` (not a hallucinated citation)

---

### Requirement: validate_references Post-Processing Guardrail
After both audit passes, `validate_references()` MUST verify every `node_id` in every gap's references against the actual retrieved chunks.

#### Scenario: Valid reference passes
- GIVEN `gap.references[0].node_id = "art-13-para-2"`
- WHEN `validate_references()` runs against `retrieval_results`
- THEN `ref.verified = True` is set

#### Scenario: Hallucinated reference raises HallucinationError
- GIVEN `gap.references[0].node_id = "art-999"` (not in any retrieved chunk)
- WHEN `validate_references()` runs
- THEN `HallucinationError` is raised with message `"Fabricated reference: art-999"`
- AND the gap is discarded (not passed to Synthesizer)

#### Scenario: validate_references has test coverage
- WHEN the test suite runs
- THEN `test_validate_references.py` covers: valid reference, hallucinated reference, empty references, multiple gaps

---

### Requirement: Confidence Tier Triage
After audit, gaps MUST be classified into three tiers and `noise` gaps filtered before Synthesizer.

#### Scenario: Confirmed tier
- GIVEN a gap with `confidence >= 0.80`
- WHEN triage runs
- THEN `confidence_tier = "confirmed"` and the gap is included in the final report

#### Scenario: Potential tier
- GIVEN a gap with `0.40 <= confidence < 0.80`
- WHEN triage runs
- THEN `confidence_tier = "potential"` and the gap appears in "Needs Human Review" appendix

#### Scenario: Noise filtered
- GIVEN a gap with `confidence < 0.40`
- WHEN triage runs
- THEN `confidence_tier = "noise"` and the gap is removed before Synthesizer input
- AND it NEVER appears in the final report

## MODIFIED Requirements

### Requirement: LangGraph Pipeline Routing — needs_more_context Structured Field
`route_after_auditor()` MUST check the structured boolean field, not a string ID sentinel.

#### Scenario: Structured field triggers retry
- GIVEN a gap with `needs_more_context: True` and `context_retry_count < 1`
- WHEN `route_after_auditor()` evaluates
- THEN it returns `"retrieve_legal"` (routes back to Retriever)

#### Scenario: String sentinel no longer accepted
- GIVEN old code path checking `g.id == "needs_more_context"`
- WHEN tests run post-migration
- THEN that code path does NOT exist in `route_after_auditor()`
