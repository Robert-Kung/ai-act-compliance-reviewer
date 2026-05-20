"""Vector store operations — Qdrant client with hybrid search (dense + sparse BM25).

Collection: eu_ai_act_chunks
  - Dense vector: BGE-M3 (1024-dim) or OpenAI text-embedding-3-small (1536-dim)
  - Sparse vector: BM25 for keyword matching (legal term precision)
"""

import hashlib
import re
from app.config import get_settings

# BM25 tokenizer for sparse vectors
_WORD_RE = re.compile(r"\b[a-z][a-z0-9\-]{1,30}\b")


def _tokenize(text: str) -> dict[str, float]:
    """Simple term frequency tokenizer for BM25 sparse vector."""
    words = _WORD_RE.findall(text.lower())
    tf: dict[str, float] = {}
    for w in words:
        tf[w] = tf.get(w, 0) + 1.0
    return tf


async def get_qdrant_client():
    """Get Qdrant async client instance."""
    from qdrant_client import AsyncQdrantClient

    settings = get_settings()
    return AsyncQdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)


async def ensure_collection(vector_size: int = 1024) -> None:
    """Create the eu_ai_act_chunks collection with dense + sparse vectors if not exists.
    If the collection exists with a different vector size, it is recreated."""
    from qdrant_client.models import (
        Distance,
        VectorParams,
        SparseVectorParams,
        SparseIndexParams,
    )

    client = await get_qdrant_client()
    collections = await client.get_collections()
    existing = [c.name for c in collections.collections]

    if "eu_ai_act_chunks" in existing:
        info = await client.get_collection("eu_ai_act_chunks")
        current_size = info.config.params.vectors["dense"].size
        if current_size == vector_size:
            return  # already correct
        # Dimension mismatch — refuse to silently destroy existing data
        raise RuntimeError(
            f"Collection 'eu_ai_act_chunks' has dimension {current_size} but "
            f"the current embedding model produces {vector_size}-dim vectors. "
            "Delete the collection manually (or run with --force-recreate) before re-ingesting."
        )

    await client.create_collection(
        collection_name="eu_ai_act_chunks",
        vectors_config={
            "dense": VectorParams(size=vector_size, distance=Distance.COSINE)
        },
        sparse_vectors_config={
            "bm25": SparseVectorParams(index=SparseIndexParams())
        },
    )


async def embed_text(text: str) -> list[float]:
    """
    Generate embedding for a text string using the configured embedding provider.

    Supports:
    - Local BGE-M3 server (OpenAI-compatible API)
    - OpenAI text-embedding-3-small (fallback)
    """
    settings = get_settings()

    if settings.embedding_provider == "local":
        import httpx

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{settings.embedding_server_base_url}/v1/embeddings",
                json={"input": text, "model": settings.embedding_model},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    else:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.openai_api_key)
        resp = await client.embeddings.create(
            input=text, model=settings.openai_embedding_model
        )
        return resp.data[0].embedding


def build_sparse_vector(text: str) -> tuple[list[int], list[float]]:
    """Build a sparse vector (indices, values) from text for BM25 matching."""
    tf = _tokenize(text)
    if not tf:
        return [], []
    # Deterministic hash — Python's hash() is randomized per-process (PYTHONHASHSEED),
    # so indices built at ingestion time would never match those built at query time.
    indices = []
    values = []
    for token, count in tf.items():
        idx = int(hashlib.md5(token.encode()).hexdigest()[:8], 16) % (2**31)
        indices.append(idx)
        values.append(count)
    return indices, values
