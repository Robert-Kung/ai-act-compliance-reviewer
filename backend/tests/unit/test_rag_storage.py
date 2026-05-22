"""RAG-optimization unit tests — storage + retrieval correctness.

Covers the 7 plan-mandated tests from rag-optimization tasks.md §1.3 / §2 / §3:
  1. store_vectors batches upserts at QDRANT_UPSERT_BATCH_SIZE boundaries
  2. hybrid_search deduplicates node IDs before graph expansion
  3. GraphStore singleton identity (same object on repeated instantiation)
  4. store_vectors skips chunks whose embed_text() raises
  5. store_graph([]) returns 0 without touching Neo4j
  6. GraphStore.close() resets _instance so next call creates a fresh driver
  7. close_clients() allows Qdrant client re-initialisation after teardown
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_chunk(chunk_id: str, text: str = "Some legal text."):
    from app.rag.ingestion import LegalChunk, LegalChunkMetadata
    return LegalChunk(
        metadata=LegalChunkMetadata(chunk_id=chunk_id, level="article"),
        text=text,
    )


def _reset_graphstore():
    """Forcefully clear the GraphStore singleton between tests."""
    from app.rag.graph_store import GraphStore
    GraphStore._instance = None
    GraphStore._driver = None


# ── 1. store_vectors batches upserts ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_store_vectors_batches_upserts():
    """150 chunks / batch-size-100 → exactly 2 client.upsert() calls."""
    from app.constants import QDRANT_UPSERT_BATCH_SIZE
    from app.rag.ingestion import EUAIActIngestionPipeline

    assert QDRANT_UPSERT_BATCH_SIZE == 100

    chunks = [_make_chunk(f"art-{i}") for i in range(150)]
    fake_embedding = [0.1] * 1024
    fake_client = AsyncMock()

    # store_vectors does local imports from app.rag.vector_store — patch at the source
    with (
        patch("app.rag.vector_store.embed_text", AsyncMock(return_value=fake_embedding)),
        patch("app.rag.vector_store.ensure_collection", AsyncMock()),
        patch("app.rag.vector_store.get_qdrant_client", AsyncMock(return_value=fake_client)),
    ):
        pipeline = object.__new__(EUAIActIngestionPipeline)
        n = await pipeline.store_vectors(chunks)

    assert n == 150
    assert fake_client.upsert.call_count == 2  # ceil(150 / 100)


# ── 2. hybrid_search dedup ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_hybrid_search_expands_unique_nids_only():
    """5 vector hits with 2 duplicate node_ids → _graph_expand called 3 times."""
    from app.rag import hybrid_retriever

    vector_hits = [
        {"node_id": "art-5",  "article": "Art 5",  "text": "t", "relevance_score": 0.9, "related_nodes": []},
        {"node_id": "art-9",  "article": "Art 9",  "text": "t", "relevance_score": 0.8, "related_nodes": []},
        {"node_id": "art-5",  "article": "Art 5",  "text": "t", "relevance_score": 0.7, "related_nodes": []},  # dup
        {"node_id": "art-13", "article": "Art 13", "text": "t", "relevance_score": 0.6, "related_nodes": []},
        {"node_id": "art-9",  "article": "Art 9",  "text": "t", "relevance_score": 0.5, "related_nodes": []},  # dup
    ]

    expand_call_count = 0

    async def _fake_graph_expand(node_id, hops=2):
        nonlocal expand_call_count
        expand_call_count += 1
        return []

    with (
        patch.object(hybrid_retriever, "_hybrid_vector_search", AsyncMock(return_value=vector_hits)),
        patch.object(hybrid_retriever, "_graph_expand", side_effect=_fake_graph_expand),
    ):
        results = await hybrid_retriever.hybrid_search("test query")

    assert expand_call_count == 3  # art-5, art-9, art-13 — each expanded exactly once


# ── 3. GraphStore singleton identity ─────────────────────────────────────────

def test_graphstore_singleton_identity():
    """GraphStore() is GraphStore() — same Python object every time."""
    _reset_graphstore()
    with patch("neo4j.AsyncGraphDatabase.driver", return_value=MagicMock()):
        from app.rag.graph_store import GraphStore
        a = GraphStore()
        b = GraphStore()
        assert a is b


# ── 4. store_vectors skips failed embeds ─────────────────────────────────────

@pytest.mark.asyncio
async def test_store_vectors_skips_failed_embeds():
    """One embed failure → that chunk omitted; remaining chunks still upserted."""
    from app.rag.ingestion import EUAIActIngestionPipeline

    chunks = [_make_chunk("art-1"), _make_chunk("art-2"), _make_chunk("art-3")]
    fake_embedding = [0.1] * 1024
    call_count = 0

    async def _embed_with_one_failure(text, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("embedding server timeout")
        return fake_embedding

    fake_client = AsyncMock()

    with (
        patch("app.rag.vector_store.embed_text", side_effect=_embed_with_one_failure),
        patch("app.rag.vector_store.ensure_collection", AsyncMock()),
        patch("app.rag.vector_store.get_qdrant_client", AsyncMock(return_value=fake_client)),
    ):
        pipeline = object.__new__(EUAIActIngestionPipeline)
        n = await pipeline.store_vectors(chunks)

    assert n == 2  # chunk art-2 skipped, art-1 and art-3 upserted
    assert fake_client.upsert.call_count == 1  # 2 points fit in one batch


# ── 5. store_graph([]) returns 0 ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_store_graph_empty_returns_zero():
    """store_graph([]) must return 0 without touching Neo4j or calling ensure_schema.

    The early-return guard fires before the local `from app.rag.graph_store import ...`
    so there is nothing to mock — we just verify the return value.
    """
    from app.rag.ingestion import EUAIActIngestionPipeline

    pipeline = object.__new__(EUAIActIngestionPipeline)
    result = await pipeline.store_graph([])
    assert result == 0


# ── 6. GraphStore.close() resets instance ────────────────────────────────────

@pytest.mark.asyncio
async def test_graphstore_close_resets_instance():
    """After close(), _instance and _driver are None; next call builds a fresh driver."""
    _reset_graphstore()
    mock_driver = AsyncMock()
    mock_driver.close = AsyncMock()

    with patch("neo4j.AsyncGraphDatabase.driver", return_value=mock_driver):
        from app.rag.graph_store import GraphStore
        store = GraphStore()
        assert GraphStore._instance is not None

        await store.close()

    assert GraphStore._instance is None
    assert GraphStore._driver is None

    # A new instantiation should produce a fresh driver
    mock_driver2 = AsyncMock()
    with patch("neo4j.AsyncGraphDatabase.driver", return_value=mock_driver2):
        store2 = GraphStore()
        assert store2._driver is mock_driver2


# ── 7. close_clients() allows re-init ────────────────────────────────────────

@pytest.mark.asyncio
async def test_close_clients_allows_qdrant_reinit():
    """After close_clients(), get_qdrant_client() returns a new AsyncQdrantClient."""
    import app.rag.vector_store as vs

    # Force a known singleton into place
    first_client = AsyncMock()
    first_client.close = AsyncMock()
    vs._qdrant_client = first_client

    await vs.close_clients()
    assert vs._qdrant_client is None

    second_client = AsyncMock()
    # get_qdrant_client() does a local `from qdrant_client import AsyncQdrantClient as _AQC`
    # so we must patch at the qdrant_client package level
    with patch("qdrant_client.AsyncQdrantClient", return_value=second_client):
        result = await vs.get_qdrant_client()

    assert result is not first_client
    # Cleanup
    vs._qdrant_client = None
