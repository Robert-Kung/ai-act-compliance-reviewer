"""Hybrid retriever — combines vector search (Qdrant) with graph traversal (Neo4j)."""

from app.services.orchestrator import LegalChunk


async def hybrid_search(query: str, top_k: int = 5) -> list[LegalChunk]:
    """
    Perform hybrid search: vector similarity + graph expansion.

    Pipeline:
    1. Embed the query using the configured embedding model
    2. Search Qdrant for Top-K similar chunks
    3. For each result, query Neo4j for 1-2 hop related nodes
    4. Merge and return enriched results

    Args:
        query: The search query string.
        top_k: Number of top results from vector search.

    Returns:
        List of legal chunks with graph-expanded context.
    """
    # Step 1: Vector search
    vector_results = await _vector_search(query, top_k=top_k)

    # Step 2: Graph expansion
    expanded = []
    for chunk in vector_results:
        related = await _graph_expand(chunk["node_id"], hops=2)
        chunk["related_nodes"] = related
        expanded.append(chunk)

    return expanded


async def _vector_search(query: str, top_k: int = 5) -> list[LegalChunk]:
    """Search Qdrant for semantically similar legal chunks."""
    # TODO: Implement after knowledge ingestion
    # 1. Embed query via embedding server
    # 2. Query Qdrant collection "eu_ai_act_chunks"
    # 3. Return top-k results with metadata
    return []


async def _graph_expand(node_id: str, hops: int = 2) -> list[str]:
    """Expand a legal node via Neo4j graph traversal."""
    # TODO: Implement after Neo4j ingestion
    # MATCH (n {id: $node_id})-[:REFERENCES*1..hops]-(related)
    # RETURN related.id
    return []
