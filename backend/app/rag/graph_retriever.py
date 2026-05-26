"""Graph retriever — pure Neo4j graph queries returning `set[str]` of article ids.

D12 / D16: Concept and Actor nodes are *traversal hubs*, not text sources.
Their `id` is NULL by design — all text comes from Qdrant paragraph chunks
keyed by Article id / Annex chunk id. This module never returns Concept or
Actor ids in its result sets.
"""

from __future__ import annotations

import structlog

_log = structlog.get_logger(__name__)


async def articles_for_concept(concept: str) -> set[str]:
    """Articles that REGULATE a given concept. Empty set on Neo4j failure (F2)."""
    if not concept:
        return set()
    try:
        from app.rag.graph_store import query_articles_by_concept

        ids = await query_articles_by_concept(concept, ids_only=True)
        return {i for i in ids if isinstance(i, str) and i}
    except Exception as exc:  # noqa: BLE001
        _log.warning("graph_retriever_concept_failed", concept=concept, error=str(exc))
        return set()


async def articles_for_actor(actor: str) -> set[str]:
    """Articles that IMPOSE_OBLIGATION_ON a given actor. Empty set on Neo4j failure."""
    if not actor:
        return set()
    try:
        from app.rag.graph_store import query_articles_by_actor

        ids = await query_articles_by_actor(actor, ids_only=True)
        return {i for i in ids if isinstance(i, str) and i}
    except Exception as exc:  # noqa: BLE001
        _log.warning("graph_retriever_actor_failed", actor=actor, error=str(exc))
        return set()


async def expand_from_articles(article_ids: set[str], hops: int = 1) -> set[str]:
    """REFERENCES expansion limited to Article + Annex labels (excludes Concept/Actor).

    Raises ValueError for out-of-range `hops` (programmer error — fail loud); all
    other Neo4j failures soft-degrade to an empty set with a warning.
    """
    if not article_ids:
        return set()
    if not (1 <= hops <= 3):
        raise ValueError(f"hops must be 1-3, got {hops}")
    try:
        from app.rag.graph_store import expand_articles_via_references

        ids = await expand_articles_via_references(article_ids, hops=hops)
        return {i for i in ids if isinstance(i, str) and i}
    except Exception as exc:  # noqa: BLE001
        _log.warning("graph_retriever_expand_failed", error=str(exc))
        return set()
