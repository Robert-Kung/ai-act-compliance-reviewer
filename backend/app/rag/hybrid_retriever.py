"""Hybrid retriever — Qdrant hybrid search (dense+BM25) + Neo4j graph expansion.

Search pipeline:
  1. Dense embed query → Qdrant cosine similarity (semantic)
  2. Sparse BM25 query → Qdrant keyword match (exact terms like "Article 6(1)")
  3. Fuse results with Reciprocal Rank Fusion (RRF)
  4. Two-pass graph expansion:
       Pass 1 — collect unique node_ids from vector results
       Pass 2 — asyncio.gather over _graph_expand(nid) for each unique id
  5. Merge, deduplicate, return enriched chunk list
"""

import asyncio
from typing import Any

import structlog

from app.services.orchestrator import LegalChunk

logger = structlog.get_logger()

# Module-level cap on concurrent Neo4j sessions across all in-flight requests.
# Per-request Semaphore(10) only bounds a single request; under concurrent load
# N requests × 10 sessions each would exhaust the driver pool silently.
_NEO4J_SEM = asyncio.Semaphore(10)


async def hybrid_search(
    query: str,
    top_k: int = 20,
    min_score: float = 0.005,
) -> list[LegalChunk]:
    """
    Hybrid vector + sparse + graph search.

    Uses top_k=20 with min_score=0.005 floor filter (RRF score range compatible).
    Qdrant RRF fused scores are rank-based: 1/(k+rank) with k=60; max ≈ 0.016 for 756 chunks.
    score_threshold=0.40 would return zero results — use min_score instead.

    Returns LegalChunk-compatible dicts (used by the Legal Retriever agent).
    Falls back to empty list if vector / graph stores are not yet populated.
    """
    vector_results = await _hybrid_vector_search(query, top_k=top_k, min_score=min_score)
    if not vector_results:
        return []

    # Pass 1 — collect unique node IDs (preserving original order for dedup below)
    unique_nids: list[str] = []
    seen_for_expand: set[str] = set()
    for hit in vector_results:
        nid = hit.get("node_id", "")
        if nid and nid not in seen_for_expand:
            seen_for_expand.add(nid)
            unique_nids.append(nid)

    # Pass 2 — parallel graph expansion; _NEO4J_SEM caps total concurrent sessions globally
    async def _expand_with_sem(nid: str) -> list[dict[str, Any]]:
        async with _NEO4J_SEM:
            return await _graph_expand(nid, hops=2)

    expansion_results = await asyncio.gather(
        *[_expand_with_sem(nid) for nid in unique_nids],
        return_exceptions=True,
    )

    # Build nid → related mapping (skip failed expansions)
    nid_to_related: dict[str, list[dict[str, Any]]] = {}
    for nid, result in zip(unique_nids, expansion_results):
        if isinstance(result, Exception):
            logger.warning("graph_expand_failed", node_id=nid, error=str(result))
            nid_to_related[nid] = []
        else:
            nid_to_related[nid] = result

    # Merge vector hits + graph neighbours, deduplicating by id
    expanded: list[LegalChunk] = []
    seen_ids: set[str] = set()

    for hit in vector_results:
        nid = hit.get("node_id", "")
        if nid not in seen_ids:
            seen_ids.add(nid)
            expanded.append(hit)

        for rel in nid_to_related.get(nid, []):
            rel_id = rel.get("id", "")
            if rel_id and rel_id not in seen_ids:
                seen_ids.add(rel_id)
                expanded.append(
                    {
                        "node_id": rel_id,
                        "article": rel.get("title", ""),
                        "text": rel.get("text") or "",
                        "relevance_score": hit.get("relevance_score", 0) * 0.8,
                        "related_nodes": [],
                    }
                )

    return expanded


async def _hybrid_vector_search(
    query: str, top_k: int = 20, min_score: float = 0.005
) -> list[dict[str, Any]]:
    """Qdrant hybrid: dense + sparse BM25 with RRF fusion.

    Uses min_score floor filter instead of score_threshold — RRF scores are rank-based
    (1/(k+rank), k=60) so the max possible score for 756 chunks is ~0.016.
    """
    try:
        from qdrant_client.models import (
            FusionQuery,
            Fusion,
            Prefetch,
            SparseVector,
        )
        from app.rag.vector_store import embed_text, get_qdrant_client, build_sparse_vector

        embedding = await embed_text(query)
        indices, values = build_sparse_vector(query)
        client = await get_qdrant_client()

        # Build prefetch legs — only include sparse leg when tokens exist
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

        # Use query_points with prefetch for hybrid RRF fusion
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


async def _graph_expand(node_id: str, hops: int = 2) -> list[dict[str, Any]]:
    """Expand a legal node via Neo4j graph traversal."""
    try:
        from app.rag.graph_store import query_related_nodes

        return await query_related_nodes(node_id, hops=hops)
    except Exception as exc:  # noqa: BLE001
        logger.warning("graph_expansion_unavailable", node_id=node_id, error=str(exc))
        return []
