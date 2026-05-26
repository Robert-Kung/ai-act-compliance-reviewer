"""Hybrid retriever — 3-stage metadata-first orchestrator (Lane C).

Pipeline:
  1. Rule layer    → metadata_store.required_articles(feature.risk_domain)
  2. Graph layer   → graph_retriever.articles_for_concept / _for_actor,
                     then expand_from_articles(..., hops=1)
  3. Vector rerank → vector_reranker.rerank(query, article_ids, top_k)

Fallback (D10): if rule + graph union yields < 5 reranked chunks, fall back to
the original whole-KB hybrid_search and tag chunks `selection_reason="vector_fallback"`.

The legacy `hybrid_search(query, top_k, min_score)` signature is preserved so
existing callers (debug endpoint, tests) keep working. When `feature=None` we
short-circuit to vector_fallback — the only path that does not need a feature.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

import structlog

from app.services.orchestrator import LegalChunk, SystemFeature

logger = structlog.get_logger(__name__)

# Threshold: if rule + graph + rerank yields fewer than this many chunks,
# we fall back to whole-KB hybrid search (D10).
_FALLBACK_THRESHOLD = 5


async def hybrid_search(
    query: str,
    top_k: int = 20,
    min_score: float = 0.005,
    *,
    feature: Optional[SystemFeature] = None,
) -> list[LegalChunk]:
    """3-stage orchestrator. With `feature=None`, behaves as legacy whole-KB search.

    Returns chunks with `selection_reason` ∈ {rule, graph_concept, graph_actor,
    graph_reference, vector_rerank, vector_fallback}.
    """
    # Legacy callers (no feature context) → whole-KB vector fallback path.
    if feature is None:
        return await _vector_fallback(query, top_k=top_k, min_score=min_score)

    from app.rag import graph_retriever, metadata_store, vector_reranker

    risk_domain = feature.get("risk_domain", "") or ""

    # ── Stage 1: Rule layer ───────────────────────────────────────────────────
    rule_ids: set[str] = metadata_store.required_articles(risk_domain)

    # ── Stage 2: Graph layer ──────────────────────────────────────────────────
    legal_concepts = feature.get("legal_concepts", []) or []  # Lane D field
    triggered_actors = feature.get("triggered_actors", []) or []  # Lane D field

    concept_tasks = [graph_retriever.articles_for_concept(c) for c in legal_concepts]
    actor_tasks = [graph_retriever.articles_for_actor(a) for a in triggered_actors]

    concept_results, actor_results = await asyncio.gather(
        asyncio.gather(*concept_tasks, return_exceptions=False) if concept_tasks else _empty_list(),
        asyncio.gather(*actor_tasks, return_exceptions=False) if actor_tasks else _empty_list(),
    )

    graph_concept_ids: set[str] = set().union(*concept_results) if concept_results else set()
    graph_actor_ids: set[str] = set().union(*actor_results) if actor_results else set()

    seed_ids = rule_ids | graph_concept_ids | graph_actor_ids
    graph_reference_ids: set[str] = (
        await graph_retriever.expand_from_articles(seed_ids, hops=1) if seed_ids else set()
    )
    # `expand_from_articles` includes the seed nodes themselves in some Cypher
    # configurations — strip them so reason-tagging assigns the strongest reason.
    graph_reference_ids -= seed_ids

    # First-wins reason map (rule > graph_concept > graph_actor > graph_reference).
    reason_by_id: dict[str, str] = {}
    for nid in rule_ids:
        reason_by_id[nid] = "rule"
    for nid in graph_concept_ids:
        reason_by_id.setdefault(nid, "graph_concept")
    for nid in graph_actor_ids:
        reason_by_id.setdefault(nid, "graph_actor")
    for nid in graph_reference_ids:
        reason_by_id.setdefault(nid, "graph_reference")

    union_ids = set(reason_by_id.keys())

    logger.info(
        "retriever_stage_sizes",
        feature=feature.get("name"),
        risk_domain=risk_domain,
        rule=len(rule_ids),
        graph_concept=len(graph_concept_ids),
        graph_actor=len(graph_actor_ids),
        graph_reference=len(graph_reference_ids),
        union=len(union_ids),
    )

    # ── Stage 3: Vector rerank within bounded set ─────────────────────────────
    reranked: list[LegalChunk] = []
    if union_ids:
        reranked = await vector_reranker.rerank(
            query=query, article_ids=union_ids, top_k=top_k, min_score=min_score
        )

    # Reapply first-wins reason: rule/graph trumps vector_rerank.
    # Chunks carry both `node_id` (the chunk id, e.g. "art-5-p1") and `article_id`
    # (the parent article, "art-5"). The rule/graph layers populate `reason_by_id`
    # with article-level ids, so the lookup must try `article_id` first; Annex /
    # Definition chunks (where chunk_id IS the rule-set id) match via node_id.
    for chunk in reranked:
        first_reason = (
            reason_by_id.get(chunk.get("article_id", "") or "")
            or reason_by_id.get(chunk["node_id"])
        )
        if first_reason:
            chunk["selection_reason"] = first_reason

    # ── Fallback (D10) ────────────────────────────────────────────────────────
    if len(reranked) < _FALLBACK_THRESHOLD:
        logger.info(
            "retriever_fallback_triggered",
            feature=feature.get("name"),
            metadata_chunks=len(reranked),
            threshold=_FALLBACK_THRESHOLD,
        )
        fallback = await _vector_fallback(query, top_k=top_k, min_score=min_score)
        # Merge — keep reranked first (their tagged reasons), then dedup by node_id.
        seen = {c["node_id"] for c in reranked}
        for c in fallback:
            if c["node_id"] not in seen:
                seen.add(c["node_id"])
                reranked.append(c)

    return reranked[:top_k]


async def _empty_list() -> list:
    return []


# ── Legacy whole-KB hybrid search (fallback path) ─────────────────────────────


async def _vector_fallback(
    query: str, top_k: int = 20, min_score: float = 0.005
) -> list[LegalChunk]:
    """Whole-KB hybrid (dense + sparse RRF), no filter. Tags `vector_fallback`."""
    raw = await _hybrid_vector_search(query, top_k=top_k, min_score=min_score)
    out: list[LegalChunk] = []
    for h in raw:
        chunk: LegalChunk = LegalChunk(
            node_id=h.get("node_id", ""),
            article=h.get("article", ""),
            text=h.get("text", ""),
            relevance_score=h.get("relevance_score", 0.0),
            related_nodes=h.get("related_nodes", []) or [],
            selection_reason="vector_fallback",
        )
        article_id = h.get("article_id")
        if isinstance(article_id, str) and article_id:
            chunk["article_id"] = article_id
        out.append(chunk)
    return out


async def _hybrid_vector_search(
    query: str, top_k: int = 20, min_score: float = 0.005
) -> list[dict[str, Any]]:
    """Whole-KB Qdrant hybrid (dense + sparse BM25, RRF)."""
    try:
        from qdrant_client.models import (
            Fusion,
            FusionQuery,
            Prefetch,
            SparseVector,
        )
        from app.rag.vector_store import build_sparse_vector, embed_text, get_qdrant_client

        embedding = await embed_text(query)
        indices, values = build_sparse_vector(query)
        client = await get_qdrant_client()

        prefetch_legs = [
            Prefetch(query=embedding, using="dense", limit=top_k * 2),
        ]
        if indices:
            prefetch_legs.append(
                Prefetch(
                    query=SparseVector(indices=indices, values=values),
                    using="bm25",
                    limit=top_k * 2,
                )
            )

        hits = await client.query_points(
            collection_name="eu_ai_act_chunks",
            prefetch=prefetch_legs,
            query=FusionQuery(fusion=Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        return [
            {
                "node_id": h.payload.get("chunk_id", ""),
                "article": h.payload.get("title", ""),
                "article_id": h.payload.get("article_id", ""),
                "text": h.payload.get("text", ""),
                "relevance_score": h.score,
                "related_nodes": h.payload.get("related_nodes", []),
            }
            for h in hits.points
            if h.score >= min_score
        ]
    except Exception as exc:  # noqa: BLE001
        logger.warning("hybrid_vector_search_unavailable", error=str(exc))
        return []
