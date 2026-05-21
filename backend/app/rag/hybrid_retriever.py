"""Hybrid retriever — Qdrant hybrid search (dense+BM25) + Neo4j graph expansion.

Search pipeline:
  1. Dense embed query → Qdrant cosine similarity (semantic)
  2. Sparse BM25 query → Qdrant keyword match (exact terms like "Article 6(1)")
  3. Fuse results with Reciprocal Rank Fusion (RRF)
  4. For each hit, expand 2 hops in Neo4j (REFERENCES / CONTAINS / REGULATES)
  5. Merge, deduplicate, return enriched chunk list
"""

import logging
from typing import Any

from app.services.orchestrator import LegalChunk

logger = logging.getLogger(__name__)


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

    expanded: list[LegalChunk] = []
    seen_ids: set[str] = set()

    for hit in vector_results:
        nid: str = hit.get("node_id", "")
        if nid not in seen_ids:
            seen_ids.add(nid)
            expanded.append(hit)

        # Graph expansion — add related nodes not yet in result set
        related = await _graph_expand(nid, hops=2)
        for rel in related:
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
        logger.warning("Hybrid vector search unavailable: %s", exc)
        return []


async def _graph_expand(node_id: str, hops: int = 2) -> list[dict[str, Any]]:
    """Expand a legal node via Neo4j graph traversal."""
    try:
        from app.rag.graph_store import query_related_nodes

        return await query_related_nodes(node_id, hops=hops)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Graph expansion unavailable: %s", exc)
        return []

