"""Vector reranker — bounded hybrid (dense + sparse RRF) over a Qdrant filter.

Lane C D9: We do NOT search the full 756-chunk KB. The caller (`hybrid_retriever`
orchestrator) hands us the article_id set surfaced by the rule + graph layers;
we filter Qdrant down to those Article paragraph chunks + the Annex / Definition
chunks whose own `chunk_id` matches, then RRF-fuse dense + BM25 on the bounded
search space (typically < 50 chunks).
"""

from __future__ import annotations

from typing import Any

import structlog

from app.services.orchestrator import LegalChunk

_log = structlog.get_logger(__name__)


async def rerank(
    query: str,
    article_ids: set[str],
    top_k: int = 15,
    min_score: float = 0.0,
) -> list[LegalChunk]:
    """Rerank Qdrant chunks bounded by `article_ids`.

    Filter expression: `(article_id IN ids) OR (chunk_id IN ids)`.
      - First clause picks up Article paragraph chunks (payload `article_id` set).
      - Second clause picks up Annex / Definition chunks where the id IS the chunk_id
        (those payloads carry no `article_id`).

    Returns `[]` immediately (no Qdrant call) when `article_ids` is empty.
    Each returned LegalChunk is tagged `selection_reason="vector_rerank"`.
    """
    if not article_ids:
        return []

    try:
        from qdrant_client.models import (
            FieldCondition,
            Filter,
            Fusion,
            FusionQuery,
            MatchAny,
            Prefetch,
            SparseVector,
        )
        from app.rag.vector_store import build_sparse_vector, embed_text, get_qdrant_client

        ids_list = list(article_ids)
        qdrant_filter = Filter(
            should=[
                FieldCondition(key="article_id", match=MatchAny(any=ids_list)),
                FieldCondition(key="chunk_id", match=MatchAny(any=ids_list)),
            ]
        )

        embedding = await embed_text(query)
        indices, values = build_sparse_vector(query)
        client = await get_qdrant_client()

        prefetch_legs: list[Any] = [
            Prefetch(
                query=embedding,
                using="dense",
                filter=qdrant_filter,
                limit=top_k * 2,
            ),
        ]
        if indices:
            prefetch_legs.append(
                Prefetch(
                    query=SparseVector(indices=indices, values=values),
                    using="bm25",
                    filter=qdrant_filter,
                    limit=top_k * 2,
                )
            )

        hits = await client.query_points(
            collection_name="eu_ai_act_chunks",
            prefetch=prefetch_legs,
            query=FusionQuery(fusion=Fusion.RRF),
            query_filter=qdrant_filter,
            limit=top_k,
            with_payload=True,
        )
    except Exception as exc:  # noqa: BLE001
        _log.warning("vector_rerank_unavailable", error=str(exc))
        return []

    out: list[LegalChunk] = []
    for h in hits.points:
        if h.score < min_score:
            continue
        payload = h.payload or {}
        chunk: LegalChunk = LegalChunk(
            node_id=payload.get("chunk_id", "") or "",
            article=payload.get("title", "") or "",
            text=payload.get("text", "") or "",
            relevance_score=float(h.score),
            related_nodes=payload.get("related_nodes", []) or [],
            selection_reason="vector_rerank",
        )
        article_id = payload.get("article_id")
        if isinstance(article_id, str) and article_id:
            chunk["article_id"] = article_id
        out.append(chunk)
    return out
