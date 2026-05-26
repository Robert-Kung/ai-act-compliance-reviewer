"""Legal Retriever Agent — 3-stage metadata-first retrieval (Lane C).

Pipeline per feature:
  1. metadata_store.required_articles(risk_domain) → rule baseline (set[str])
  2. graph_retriever — concept / actor articles + 1-hop REFERENCES expansion
  3. vector_reranker — Qdrant hybrid RRF over the bounded set
  Fallback: rule+graph empty AND vector_fallback also empty → RetrievalHardFailError
            (for high-risk features only; soft-warn for general_purpose).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import structlog

from app.constants import MAX_CONCURRENT_RETRIEVAL_CALLS, _ANNEX_III_DOMAINS
from app.rag import metadata_store
from app.services.orchestrator import LegalChunk, SystemFeature

_log = structlog.get_logger()

# Legacy fallback config — kept for one release per tasks.md 3.5.1.
# Read once at import time; ignored once metadata_store has the domain.
_LEGACY_REQUIRED_PATH = Path(__file__).parent.parent / "config" / "required_articles.json"
_ONTOLOGY_PATH = Path(__file__).parent.parent / "config" / "legal_ontology.json"


class RetrievalHardFailError(RuntimeError):
    """Raised when retrieval truly fails for a high-risk (Annex III) feature."""

    pass


def _load_legacy_required() -> dict[str, list[str]]:
    """Back-compat: load required_articles.json node_ids per risk_domain."""
    try:
        ra = json.loads(_LEGACY_REQUIRED_PATH.read_text())
        return {k: v["node_ids"] for k, v in ra.get("required_articles", {}).items()}
    except Exception:  # noqa: BLE001
        return {}


def _load_ontology_v1() -> dict[str, list[str]]:
    """Legacy ontology accessor — preserved for LegalOntologyMapper public surface."""
    try:
        ont = json.loads(_ONTOLOGY_PATH.read_text())
        return ont.get("tech_to_legal", {})
    except Exception:  # noqa: BLE001
        return {}


_LEGACY_REQUIRED_ARTICLES: dict[str, list[str]] = _load_legacy_required()
_TECH_TO_LEGAL: dict[str, list[str]] = _load_ontology_v1()


def _required_articles_for(risk_domain: str) -> set[str]:
    """Prefer metadata_store; fall back to legacy required_articles.json (D14)."""
    ids = metadata_store.required_articles(risk_domain)
    if ids:
        return ids
    legacy = _LEGACY_REQUIRED_ARTICLES.get(risk_domain) or []
    return set(legacy)


class LegalOntologyMapper:
    """Translates technical vocabulary → EU AI Act legal vocabulary.

    Kept for backward-compat: existing tests + Auditor still call `map_tech_terms`.
    The Retriever no longer uses it in `_generate_queries`.
    """

    def map_tech_terms(self, feature: SystemFeature) -> list[str]:
        terms: list[str] = []
        name_lower = feature["name"].lower().replace(" ", "_").replace("-", "_")
        for tech_key, legal_terms in _TECH_TO_LEGAL.items():
            if tech_key in name_lower or tech_key in feature["description"].lower():
                if tech_key in ("voice_recognition", "speech_recognition", "asr", "voice_agent"):
                    if "emotion_recognition" not in feature.get("capabilities", []):
                        terms.extend(t for t in legal_terms if "biometric" not in t.lower())
                        continue
                terms.extend(legal_terms)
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
    """Retrieve relevant EU AI Act chunks per feature (parallel, semaphore-bounded)."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_RETRIEVAL_CALLS)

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
            raise item
        if not isinstance(item, Exception):
            name, chunks = item
            results[name] = chunks

    return results


async def _retrieve_for_feature(feature: SystemFeature) -> list[LegalChunk]:
    """Single-feature retrieval via the 3-stage orchestrator.

    Hard-fail policy (Lane C): only when both metadata-driven retrieval AND
    whole-KB vector fallback come back empty for a high-risk feature.
    """
    from app.rag.hybrid_retriever import hybrid_search

    is_high_risk = feature["risk_domain"] in _ANNEX_III_DOMAINS

    # Single query: feature.name + first 200 chars of description (analyzer enforces English).
    query = f"{feature['name']} {feature.get('description', '')[:200]}".strip()

    try:
        chunks = await hybrid_search(query, top_k=20, min_score=0.0, feature=feature)
    except Exception as exc:  # noqa: BLE001
        if is_high_risk:
            raise RetrievalHardFailError(
                f"Retrieval crashed for high-risk feature '{feature['name']}' "
                f"(domain: {feature['risk_domain']}): {exc}"
            ) from exc
        _log.warning(
            "retriever_soft_fail",
            feature=feature["name"],
            domain=feature["risk_domain"],
            error=str(exc),
        )
        return []

    if not chunks:
        if is_high_risk:
            raise RetrievalHardFailError(
                f"Empty retrieval (rule+graph+fallback all empty) for high-risk feature "
                f"'{feature['name']}' (domain: {feature['risk_domain']})."
            )
        _log.warning(
            "zero_chunks_general_purpose",
            feature=feature["name"],
            domain=feature["risk_domain"],
        )

    return chunks


def _generate_queries(feature: SystemFeature) -> list[str]:
    """Lane C: single technical query — `feature.name + " " + description[:200]`.

    Ontology and domain queries were removed (3.5.2): ontology lookup now lives
    in `metadata_store`, domain routing is handled by the rule layer. Kept as a
    one-element list so existing test imports do not break.
    """
    return [f"{feature['name']} {feature.get('description', '')[:200]}".strip()]
