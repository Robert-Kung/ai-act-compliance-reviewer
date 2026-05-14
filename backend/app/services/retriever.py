"""Legal Retriever Agent — hybrid vector + graph search for relevant legislation."""

from app.services.orchestrator import LegalChunk, SystemFeature


async def run_retriever(system_features: list[SystemFeature]) -> list[LegalChunk]:
    """
    Retrieve relevant EU AI Act legal chunks based on system features.

    Pipeline:
    1. Generate search queries from system features
    2. Vector search (Qdrant) for Top-K similar chunks
    3. Graph traversal (Neo4j) to expand related nodes (1-2 hops)
    4. De-duplicate and re-rank results

    Args:
        system_features: Extracted features from the System Analyzer.

    Returns:
        List of relevant legal chunks with metadata.
    """
    # TODO: Implement actual hybrid retrieval
    # For now, return empty — will be implemented after knowledge ingestion (Phase 2)
    from app.rag.hybrid_retriever import hybrid_search

    queries = _generate_queries(system_features)
    results = []
    for query in queries:
        chunks = await hybrid_search(query)
        results.extend(chunks)

    # De-duplicate by node_id
    seen = set()
    unique_results = []
    for chunk in results:
        if chunk["node_id"] not in seen:
            seen.add(chunk["node_id"])
            unique_results.append(chunk)

    return unique_results


def _generate_queries(features: list[SystemFeature]) -> list[str]:
    """Convert system features into search queries for the RAG pipeline."""
    queries = []
    for feature in features:
        # Base query from feature
        queries.append(f"{feature['category']} {feature['name']} AI system requirements")
        # Risk-specific queries
        for indicator in feature.get("risk_indicators", []):
            queries.append(f"AI Act {indicator} obligations")
    return queries[:10]  # Limit to 10 queries
