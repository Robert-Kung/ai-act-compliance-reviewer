"""Unit tests for `app.rag.vector_reranker` (Lane C / tasks.md 3.3)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_empty_article_ids_returns_empty_no_qdrant_call():
    """`article_ids=set()` must short-circuit without touching Qdrant."""
    from app.rag import vector_reranker

    embed = AsyncMock()
    client_factory = AsyncMock()
    with (
        patch("app.rag.vector_store.embed_text", embed),
        patch("app.rag.vector_store.get_qdrant_client", client_factory),
    ):
        out = await vector_reranker.rerank("query", set(), top_k=15)

    assert out == []
    embed.assert_not_called()
    client_factory.assert_not_called()


@pytest.mark.asyncio
async def test_rerank_tags_vector_rerank_on_each_chunk():
    from app.rag import vector_reranker

    fake_points = [
        MagicMock(
            score=0.9,
            payload={
                "chunk_id": "art-13-p-1",
                "title": "Article 13",
                "text": "Transparency obligations text...",
            },
        ),
        MagicMock(
            score=0.8,
            payload={
                "chunk_id": "annex-iii-4",
                "title": "Annex III(4)",
                "text": "Employment AI scope...",
            },
        ),
    ]
    fake_result = MagicMock()
    fake_result.points = fake_points
    fake_client = MagicMock()
    fake_client.query_points = AsyncMock(return_value=fake_result)

    with (
        patch("app.rag.vector_store.embed_text", AsyncMock(return_value=[0.0] * 4)),
        patch("app.rag.vector_store.build_sparse_vector", return_value=([1, 2], [1.0, 1.0])),
        patch("app.rag.vector_store.get_qdrant_client", AsyncMock(return_value=fake_client)),
    ):
        out = await vector_reranker.rerank("query", {"art-13", "annex-iii-4"}, top_k=15)

    assert len(out) == 2
    assert all(c["selection_reason"] == "vector_rerank" for c in out)
    assert {c["node_id"] for c in out} == {"art-13-p-1", "annex-iii-4"}


@pytest.mark.asyncio
async def test_rerank_returns_empty_on_qdrant_failure():
    from app.rag import vector_reranker

    with patch(
        "app.rag.vector_store.embed_text",
        AsyncMock(side_effect=RuntimeError("embedding server down")),
    ):
        out = await vector_reranker.rerank("query", {"art-5"}, top_k=15)

    assert out == []


@pytest.mark.asyncio
async def test_rerank_filter_includes_both_article_id_and_chunk_id():
    """Both filter clauses (article_id IN ids) OR (chunk_id IN ids) must be sent.

    The first matches Article paragraph chunks; the second matches Annex /
    Definition chunks whose own chunk_id is in the union.
    """
    from app.rag import vector_reranker

    fake_result = MagicMock()
    fake_result.points = []
    fake_client = MagicMock()
    fake_client.query_points = AsyncMock(return_value=fake_result)

    captured: dict = {}

    async def _capture_query(**kwargs):
        captured.update(kwargs)
        return fake_result

    fake_client.query_points = _capture_query

    with (
        patch("app.rag.vector_store.embed_text", AsyncMock(return_value=[0.0] * 4)),
        patch("app.rag.vector_store.build_sparse_vector", return_value=([], [])),
        patch("app.rag.vector_store.get_qdrant_client", AsyncMock(return_value=fake_client)),
    ):
        await vector_reranker.rerank("q", {"art-13", "annex-iii-4"}, top_k=15)

    assert "query_filter" in captured
    qfilter = captured["query_filter"]
    assert qfilter is not None
    # SHOULD clause with two FieldConditions (article_id, chunk_id)
    keys = sorted(c.key for c in qfilter.should)
    assert keys == ["article_id", "chunk_id"]
