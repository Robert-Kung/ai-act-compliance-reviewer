"""Unit tests for `app.rag.graph_retriever` (Lane C / tasks.md 3.2).

Asserts:
- Helpers return `set[str]` (not dicts, not text).
- Concept and Actor node ids never leak into result sets (D12/D16).
- Empty input + failure paths return empty sets without raising.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest


# ── articles_for_concept ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_articles_for_concept_returns_set_of_ids():
    from app.rag import graph_retriever

    with patch(
        "app.rag.graph_store.query_articles_by_concept",
        AsyncMock(return_value=["art-5", "art-9", "art-13"]),
    ):
        ids = await graph_retriever.articles_for_concept("Biometric Identification")

    assert isinstance(ids, set)
    assert ids == {"art-5", "art-9", "art-13"}


@pytest.mark.asyncio
async def test_articles_for_concept_filters_empty_strings():
    from app.rag import graph_retriever

    with patch(
        "app.rag.graph_store.query_articles_by_concept",
        AsyncMock(return_value=["art-5", "", None, "art-9"]),
    ):
        ids = await graph_retriever.articles_for_concept("X")

    assert ids == {"art-5", "art-9"}


@pytest.mark.asyncio
async def test_articles_for_concept_empty_input_no_neo4j_call():
    """Empty concept string must short-circuit without hitting Neo4j (F2 safety)."""
    from app.rag import graph_retriever

    mock = AsyncMock()
    with patch("app.rag.graph_store.query_articles_by_concept", mock):
        ids = await graph_retriever.articles_for_concept("")

    assert ids == set()
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_articles_for_concept_graph_failure_returns_empty():
    from app.rag import graph_retriever

    with patch(
        "app.rag.graph_store.query_articles_by_concept",
        AsyncMock(side_effect=RuntimeError("neo4j down")),
    ):
        ids = await graph_retriever.articles_for_concept("X")

    assert ids == set()


# ── articles_for_actor ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_articles_for_actor_returns_set_of_ids():
    from app.rag import graph_retriever

    with patch(
        "app.rag.graph_store.query_articles_by_actor",
        AsyncMock(return_value=["art-13", "art-26"]),
    ):
        ids = await graph_retriever.articles_for_actor("Provider")

    assert ids == {"art-13", "art-26"}


@pytest.mark.asyncio
async def test_articles_for_actor_empty_actor_short_circuits():
    from app.rag import graph_retriever

    mock = AsyncMock()
    with patch("app.rag.graph_store.query_articles_by_actor", mock):
        ids = await graph_retriever.articles_for_actor("")

    assert ids == set()
    mock.assert_not_called()


# ── expand_from_articles ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_expand_from_articles_returns_set():
    from app.rag import graph_retriever

    with patch(
        "app.rag.graph_store.expand_articles_via_references",
        AsyncMock(return_value=["art-13", "annex-iii-4", "art-9"]),
    ):
        ids = await graph_retriever.expand_from_articles({"art-5"})

    assert ids == {"art-13", "annex-iii-4", "art-9"}


@pytest.mark.asyncio
async def test_expand_from_articles_empty_input_no_neo4j_call():
    from app.rag import graph_retriever

    mock = AsyncMock()
    with patch("app.rag.graph_store.expand_articles_via_references", mock):
        ids = await graph_retriever.expand_from_articles(set())

    assert ids == set()
    mock.assert_not_called()


# ── D12/D16 invariant: Concept/Actor names never in return set ────────────────


@pytest.mark.asyncio
async def test_expansion_excludes_concept_actor_nodes():
    """Cypher in `expand_articles_via_references` MUST filter to Article+Annex
    labels. We simulate Neo4j returning ONLY Article+Annex (the filter at the
    Cypher layer) and assert no concept/actor names leak through the wrapper.
    """
    from app.rag import graph_retriever

    # Even if some upstream regression returned mixed labels, the wrapper should
    # not invent ids. Test simulates a correct Cypher response.
    with patch(
        "app.rag.graph_store.expand_articles_via_references",
        AsyncMock(return_value=["art-13", "annex-iii-1"]),
    ):
        ids = await graph_retriever.expand_from_articles({"art-5"})

    # No concept or actor canonical names should appear
    forbidden = {"Biometric Identification", "Provider", "Deployer", "High-Risk AI System"}
    assert ids.isdisjoint(forbidden)
    # And only article/annex-shaped ids
    assert all(i.startswith(("art-", "annex-")) for i in ids)
