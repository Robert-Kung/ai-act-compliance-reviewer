"""Legal Retriever Agent — hybrid vector + graph search with legal ontology translation.

Pipeline per feature:
1. LegalOntologyMapper translates tech terms → EU AI Act vocabulary
2. Generate 3 query types (technical, legal vocabulary, domain-specific)
3. Qdrant hybrid search: top_k=20, min_score=0.005 (RRF score range compatible)
4. Neo4j 2-hop graph expansion
5. Domain coverage check: ensure required articles present
6. FALLBACK_QUERIES local loop for missing required articles
7. Hard-fail for Annex III features with 0 chunks after retries
"""

import asyncio
import json
from pathlib import Path

import structlog

from app.services.orchestrator import LegalChunk, SystemFeature

_log = structlog.get_logger()

_ONTOLOGY_PATH = Path(__file__).parent.parent / "config" / "legal_ontology.json"
_REQUIRED_ARTICLES_PATH = Path(__file__).parent.parent / "config" / "required_articles.json"

_ANNEX_III_DOMAINS = {
    "biometrics", "critical_infrastructure", "education", "employment",
    "essential_services", "law_enforcement", "migration_border", "justice_democracy",
}


class RetrievalHardFailError(RuntimeError):
    """Raised when retrieval fails for a high-risk (Annex III) feature after all retries."""
    pass


def _load_ontology() -> tuple[dict, dict, dict]:
    """Load ontology + required_articles configs. Returns (tech_to_legal, required_articles, fallback_queries)."""
    try:
        ont = json.loads(_ONTOLOGY_PATH.read_text())
        tech_map = ont.get("tech_to_legal", {})
    except Exception:
        tech_map = {}

    try:
        ra = json.loads(_REQUIRED_ARTICLES_PATH.read_text())
        required = {k: v["node_ids"] for k, v in ra.get("required_articles", {}).items()}
        fallback = ra.get("fallback_queries", {})
    except Exception:
        required = {}
        fallback = {}

    return tech_map, required, fallback


_TECH_TO_LEGAL, _REQUIRED_ARTICLES, _FALLBACK_QUERIES = _load_ontology()


class LegalOntologyMapper:
    """Translates technical vocabulary to EU AI Act legal vocabulary."""

    def map_tech_terms(self, feature: SystemFeature) -> list[str]:
        """Return legal vocabulary terms for a feature.

        Note: voice/ASR alone does NOT map to biometric terms. Only emotion_recognition
        capability triggers biometric categorisation vocabulary.
        """
        terms: list[str] = []
        # Lookup based on feature name keywords
        name_lower = feature["name"].lower().replace(" ", "_").replace("-", "_")
        for tech_key, legal_terms in _TECH_TO_LEGAL.items():
            if tech_key in name_lower or tech_key in feature["description"].lower():
                # Special case: voice/asr keys should NOT add biometric terms unless
                # emotion_recognition is in capabilities
                if tech_key in ("voice_recognition", "speech_recognition", "asr", "voice_agent"):
                    if "emotion_recognition" not in feature.get("capabilities", []):
                        # Include non-biometric legal terms only
                        terms.extend(t for t in legal_terms if "biometric" not in t.lower())
                        continue
                terms.extend(legal_terms)

        # Deduplicate while preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for t in terms:
            if t not in seen:
                seen.add(t)
                unique.append(t)
        return unique


_ontology_mapper = LegalOntologyMapper()


async def run_retriever(
    system_features: list[SystemFeature],
) -> dict[str, list[LegalChunk]]:
    """Retrieve relevant EU AI Act chunks per feature.

    Returns dict[feature_name, list[LegalChunk]] — per-feature attribution.
    Hard-fails (raises RetrievalHardFailError) for Annex III features that get 0 chunks.
    """
    semaphore = asyncio.Semaphore(5)

    async def _retrieve_guarded(feature: SystemFeature) -> tuple[str, list[LegalChunk]]:
        async with semaphore:
            return feature["name"], await _retrieve_for_feature(feature)

    retrieved = await asyncio.gather(
        *[_retrieve_guarded(f) for f in system_features],
        return_exceptions=True,
    )

    results: dict[str, list[LegalChunk]] = {}
    for item in retrieved:
        if isinstance(item, RetrievalHardFailError):
            raise item  # Re-raise hard failures immediately
        if not isinstance(item, Exception):
            name, chunks = item
            results[name] = chunks

    return results


async def _retrieve_for_feature(
    feature: SystemFeature,
    max_retries: int = 3,
) -> list[LegalChunk]:
    """Retrieve chunks for a single feature with coverage check + FALLBACK_QUERIES loop."""
    from app.rag.hybrid_retriever import hybrid_search

    is_high_risk = feature["risk_domain"] in _ANNEX_III_DOMAINS

    # Generate 3 query types
    queries = _generate_queries(feature)

    # Initial retrieval — parallel queries
    raw_results = await asyncio.gather(
        *[hybrid_search(q, top_k=20, min_score=0.005) for q in queries],
        return_exceptions=True,
    )

    # Check for hard Qdrant failure
    all_exceptions = [r for r in raw_results if isinstance(r, Exception)]
    if len(all_exceptions) == len(raw_results):
        # All queries failed — connection issue
        if is_high_risk:
            raise RetrievalHardFailError(
                f"Qdrant unavailable for high-risk feature '{feature['name']}' "
                f"(domain: {feature['risk_domain']}). Cannot audit without legal text."
            )
        _log.warning("qdrant_unavailable_soft", feature=feature["name"])
        return []

    # Merge results, deduplicate by node_id
    chunks = _merge_chunks([r for r in raw_results if not isinstance(r, Exception)])

    # Coverage check + FALLBACK_QUERIES loop (local, not via LangGraph routing)
    required_ids = set(_REQUIRED_ARTICLES.get(feature["risk_domain"], []))
    for attempt in range(max_retries):
        if not required_ids:
            break  # general_purpose — no required articles
        retrieved_ids = {c["node_id"] for c in chunks}
        missing = required_ids - retrieved_ids

        if not missing:
            break  # All required articles found

        if attempt >= max_retries - 1:
            # Final attempt exhausted
            if is_high_risk:
                raise RetrievalHardFailError(
                    f"Required articles {missing} not found for high-risk feature "
                    f"'{feature['name']}' (domain: {feature['risk_domain']}) "
                    f"after {max_retries} retrieval attempts."
                )
            # Soft warn for general_purpose
            _log.warning(
                "missing_required_articles_soft",
                feature=feature["name"],
                missing=list(missing),
            )
            break

        # Fire fallback queries for each missing article
        fallback_queries = [
            _FALLBACK_QUERIES[nid] for nid in missing if nid in _FALLBACK_QUERIES
        ]
        if not fallback_queries:
            break

        fallback_results = await asyncio.gather(
            *[hybrid_search(q, top_k=20, min_score=0.005) for q in fallback_queries],
            return_exceptions=True,
        )
        new_chunks = _merge_chunks(
            [r for r in fallback_results if not isinstance(r, Exception)],
            existing=chunks,
        )
        chunks = new_chunks

    # Soft warn for general_purpose zero results
    if not chunks and not is_high_risk:
        _log.warning(
            "zero_chunks_general_purpose",
            feature=feature["name"],
            domain=feature["risk_domain"],
        )

    return chunks


def _merge_chunks(
    chunk_lists: list[list[LegalChunk]],
    existing: list[LegalChunk] | None = None,
) -> list[LegalChunk]:
    """Flatten and deduplicate chunks by node_id."""
    seen: set[str] = {c["node_id"] for c in (existing or [])}
    merged: list[LegalChunk] = list(existing or [])
    for chunk_list in chunk_lists:
        for chunk in chunk_list:
            if chunk["node_id"] not in seen:
                seen.add(chunk["node_id"])
                merged.append(chunk)
    return merged


def _generate_queries(feature: SystemFeature) -> list[str]:
    """Generate 3 query types for a feature: technical, legal vocabulary, domain-specific."""
    queries: list[str] = []

    # Query type 1: Technical description
    queries.append(f"{feature['name']} {feature['description'][:200]}")

    # Query type 2: Legal vocabulary (via ontology mapping)
    legal_terms = _ontology_mapper.map_tech_terms(feature)
    if legal_terms:
        legal_query = " ".join(legal_terms[:5])  # Use top 5 terms
        queries.append(f"EU AI Act {legal_query} compliance obligations")
    else:
        queries.append(f"EU AI Act {feature['risk_domain']} AI system compliance requirements")

    # Query type 3: Domain-specific via annex_iii_ref
    annex_ref = feature.get("annex_iii_ref", "")
    if annex_ref:
        queries.append(f"Annex III {annex_ref} {feature['risk_domain']} AI requirements obligations")
    else:
        queries.append(f"Article 13 transparency {feature['risk_domain']} AI system information")

    return queries
