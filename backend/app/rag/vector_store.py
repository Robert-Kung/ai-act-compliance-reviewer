"""Vector store operations — Qdrant client with hybrid search (dense + sparse BM25).

Collection: eu_ai_act_chunks
  - Dense vector: nomic-embed-text-v2-moe (768-dim) or OpenAI text-embedding-3-small (1536-dim)
  - Sparse vector: BM25 for keyword matching (legal term precision)
"""

from __future__ import annotations

import hashlib
import re
from typing import TYPE_CHECKING, Any

from app.config import get_settings

if TYPE_CHECKING:
    import httpx
    from qdrant_client import AsyncQdrantClient

# BM25 tokenizer for sparse vectors
_WORD_RE = re.compile(r"\b[a-z][a-z0-9\-]{1,30}\b")

# Module-level connection singletons — initialised lazily on first use
_httpx_client: httpx.AsyncClient | None = None
_qdrant_client: AsyncQdrantClient | None = None
_openai_client: Any | None = None  # AsyncOpenAI singleton for the openai embedding path


def _tokenize(text: str) -> dict[str, float]:
    """Simple term frequency tokenizer for BM25 sparse vector."""
    words = _WORD_RE.findall(text.lower())
    tf: dict[str, float] = {}
    for w in words:
        tf[w] = tf.get(w, 0) + 1.0
    return tf


async def get_qdrant_client() -> AsyncQdrantClient:
    """Return the module-level Qdrant singleton, creating it on first call."""
    global _qdrant_client
    if _qdrant_client is None:
        from qdrant_client import AsyncQdrantClient as _AQC

        settings = get_settings()
        _qdrant_client = _AQC(host=settings.qdrant_host, port=settings.qdrant_port)
    return _qdrant_client


async def close_clients() -> None:
    """Close shared clients; called from FastAPI lifespan shutdown."""
    global _httpx_client, _qdrant_client, _openai_client
    if _httpx_client is not None:
        await _httpx_client.aclose()
        _httpx_client = None
    if _qdrant_client is not None:
        await _qdrant_client.close()
        _qdrant_client = None
    if _openai_client is not None:
        await _openai_client.close()
        _openai_client = None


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
    - Local nomic-embed-text-v2-moe server (OpenAI-compatible API)
    - OpenAI text-embedding-3-small (fallback)
    """
    global _httpx_client
    settings = get_settings()

    if settings.embedding_provider == "local":
        import httpx

        if _httpx_client is None:
            _httpx_client = httpx.AsyncClient(timeout=60.0)
        # Tolerate base URLs with or without the /v1 suffix (OpenAI SDK
        # convention is to include it; this project's default omits it).
        base = settings.embedding_server_base_url.rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        resp = await _httpx_client.post(
            f"{base}/embeddings",
            json={"input": text, "model": settings.embedding_model},
        )
        resp.raise_for_status()
        return resp.json()["data"][0]["embedding"]
    else:
        global _openai_client
        from openai import AsyncOpenAI

        if _openai_client is None:
            _openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
        resp = await _openai_client.embeddings.create(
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
