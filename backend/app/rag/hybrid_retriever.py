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


async def hybrid_search(query: str, top_k: int = 5) -> list[LegalChunk]:
    """
    Hybrid vector + sparse + graph search.

    Returns LegalChunk-compatible dicts (used by the Legal Retriever agent).
    Falls back to empty list if vector / graph stores are not yet populated.
    """
    vector_results = await _hybrid_vector_search(query, top_k=top_k)
    if not vector_results:
        return []

    expanded: list[LegalChunk] = []
    seen_ids: set[str] = set()

    for hit in vector_results:
        node_id: str = hit.get("chunk_id", "")
        if node_id not in seen_ids:
            seen_ids.add(node_id)
            expanded.append(hit)

        # Graph expansion — add related nodes not yet in result set
        related = await _graph_expand(node_id, hops=2)
        for rel in related:
            rel_id = rel.get("id", "")
            if rel_id and rel_id not in seen_ids:
                seen_ids.add(rel_id)
                expanded.append(
                    {
                        "chunk_id": rel_id,
                        "title": rel.get("title", ""),
                        "text": rel.get("text") or "",
                        "score": hit.get("score", 0) * 0.8,  # discounted
                        "level": "article",
                        "actors": [],
                        "concepts": [],
                    }
                )

    return expanded


async def _hybrid_vector_search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Qdrant hybrid: dense + sparse BM25 with RRF fusion."""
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

        # Use query_points with prefetch for hybrid RRF fusion
        hits = await client.query_points(
            collection_name="eu_ai_act_chunks",
            prefetch=[
                Prefetch(
                    query=embedding,
                    using="dense",
                    limit=top_k * 2,
                ),
                Prefetch(
                    query=SparseVector(indices=indices, values=values),
                    using="bm25",
                    limit=top_k * 2,
                ),
            ],
            query=FusionQuery(fusion=Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        return [
            {
                "chunk_id": h.payload.get("chunk_id", ""),
                "title": h.payload.get("title", ""),
                "text": h.payload.get("text", ""),
                "score": h.score,
                "level": h.payload.get("level", "article"),
                "actors": h.payload.get("actors", []),
                "concepts": h.payload.get("concepts", []),
            }
            for h in hits.points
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

