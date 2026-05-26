"""Unit tests for the Lane C 3-stage orchestrator in `app.rag.hybrid_retriever`.

Covers tasks.md 3.4:
- 3.4.1 hybrid_search calls metadata_store + graph_retriever + vector_reranker in order
- 3.4.2 external `hybrid_search(query)` signature preserved (feature=None → fallback)
- 3.4.3 selection_reason populated (rule > graph_concept > graph_actor > graph_reference > vector_rerank)
- 3.4.4 fallback triggers when rule+graph yields < 5 chunks after rerank
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.orchestrator import LegalChunk, SystemFeature


def _make_feature(
    name: str = "X-Ray Triage Classifier",
    risk_domain: str = "biometrics",
    legal_concepts: list[str] | None = None,
    triggered_actors: list[str] | None = None,
) -> SystemFeature:
    f: SystemFeature = {
        "name": name,
        "description": f"{name} description",
        "risk_domain": risk_domain,
        "capabilities": [],
        "annex_iii_ref": "",
        "article_50_applies": False,
        "source_section": "",
        "header_path": "",
        "raw_text_hash": "",
        "risk_indicators": [],
    }
    if legal_concepts is not None:
        f["legal_concepts"] = legal_concepts  # type: ignore[typeddict-unknown-key]
    if triggered_actors is not None:
        f["triggered_actors"] = triggered_actors  # type: ignore[typeddict-unknown-key]
    return f


def _chunk(node_id: str, reason: str = "vector_rerank") -> LegalChunk:
    return LegalChunk(
        node_id=node_id,
        article=f"Article for {node_id}",
        text="Some legal text.",
        relevance_score=0.5,
        related_nodes=[],
        selection_reason=reason,
    )


# ── 3.4.2: legacy signature (feature=None) → vector_fallback path ─────────────


@pytest.mark.asyncio
async def test_legacy_signature_without_feature_uses_vector_fallback():
    from app.rag import hybrid_retriever

    fake_hits = [
        {"node_id": "art-5", "article": "Art 5", "text": "t", "relevance_score": 0.9, "related_nodes": []},
    ]
    with patch.object(
        hybrid_retriever, "_hybrid_vector_search", AsyncMock(return_value=fake_hits)
    ):
        results = await hybrid_retriever.hybrid_search("query")

    assert len(results) == 1
    assert results[0]["selection_reason"] == "vector_fallback"


# ── 3.4.1: 3-stage call order ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_three_stage_orchestrator_invokes_all_layers():
    from app.rag import hybrid_retriever

    feature = _make_feature(
        legal_concepts=["Biometric Identification"],
        triggered_actors=["Provider"],
    )

    # Mock each layer
    rerank_mock = AsyncMock(
        return_value=[
            _chunk("art-5"),
            _chunk("art-13"),
            _chunk("art-9"),
            _chunk("annex-iii-1"),
            _chunk("art-10"),
        ]
    )
    fallback_mock = AsyncMock(return_value=[])

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value={"art-5", "art-13"},
        ),
        patch(
            "app.rag.graph_retriever.articles_for_concept",
            AsyncMock(return_value={"art-9"}),
        ),
        patch(
            "app.rag.graph_retriever.articles_for_actor",
            AsyncMock(return_value={"art-26"}),
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value={"annex-iii-1"}),
        ),
        patch("app.rag.vector_reranker.rerank", rerank_mock),
        patch.object(hybrid_retriever, "_vector_fallback", fallback_mock),
    ):
        chunks = await hybrid_retriever.hybrid_search("query", feature=feature)

    # Verify rerank was called with the union of rule + graph ids
    args, kwargs = rerank_mock.call_args
    sent_ids = kwargs.get("article_ids") or (args[1] if len(args) > 1 else None)
    assert sent_ids is not None
    assert {"art-5", "art-13", "art-9", "art-26", "annex-iii-1"}.issubset(sent_ids)

    # 5 chunks → no fallback
    fallback_mock.assert_not_called()
    assert len(chunks) == 5


# ── 3.4.3: selection_reason priority ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_selection_reason_priority_rule_beats_graph_beats_vector():
    """An id surfaced by rule + vector_rerank should be tagged "rule" (first-wins)."""
    from app.rag import hybrid_retriever

    feature = _make_feature(
        legal_concepts=["Biometric Identification"],
        triggered_actors=[],
    )

    # rerank returns chunks; one is in rule set, one is in graph_concept set,
    # one is only seen by the reranker.
    rerank_chunks = [
        _chunk("art-5"),          # rule
        _chunk("art-9"),          # graph_concept
        _chunk("art-26"),         # graph_reference
        _chunk("art-100"),        # vector_rerank only
        _chunk("art-101"),        # vector_rerank only
    ]

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value={"art-5"},
        ),
        patch(
            "app.rag.graph_retriever.articles_for_concept",
            AsyncMock(return_value={"art-9"}),
        ),
        patch(
            "app.rag.graph_retriever.articles_for_actor",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value={"art-26"}),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=rerank_chunks),
        ),
    ):
        chunks = await hybrid_retriever.hybrid_search("query", feature=feature)

    by_id = {c["node_id"]: c["selection_reason"] for c in chunks}
    assert by_id["art-5"] == "rule"
    assert by_id["art-9"] == "graph_concept"
    assert by_id["art-26"] == "graph_reference"
    assert by_id["art-100"] == "vector_rerank"
    assert by_id["art-101"] == "vector_rerank"


# ── 3.4.4: fallback when rule + graph yields too few chunks ───────────────────


@pytest.mark.asyncio
async def test_fallback_triggers_when_metadata_chunks_below_threshold():
    from app.rag import hybrid_retriever

    feature = _make_feature(legal_concepts=[], triggered_actors=[])

    # Rule yields 1 id → rerank returns 1 chunk → below threshold (5) → fallback fires
    rerank_chunks = [_chunk("art-5")]
    fallback_chunks = [
        LegalChunk(
            node_id="art-99",
            article="Article 99",
            text="t",
            relevance_score=0.4,
            related_nodes=[],
            selection_reason="vector_fallback",
        ),
    ]

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value={"art-5"},
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=rerank_chunks),
        ),
        patch.object(
            hybrid_retriever,
            "_vector_fallback",
            AsyncMock(return_value=fallback_chunks),
        ),
    ):
        chunks = await hybrid_retriever.hybrid_search("query", feature=feature)

    ids = {c["node_id"] for c in chunks}
    assert "art-5" in ids  # rule chunk preserved
    assert "art-99" in ids  # fallback chunk merged
    # rule tag preserved on art-5
    by_id = {c["node_id"]: c["selection_reason"] for c in chunks}
    assert by_id["art-5"] == "rule"
    assert by_id["art-99"] == "vector_fallback"


# ── No legal_concepts / triggered_actors → still works (rule-only) ────────────


@pytest.mark.asyncio
async def test_feature_without_legal_concepts_still_runs_rule_layer():
    from app.rag import hybrid_retriever

    feature = _make_feature(
        legal_concepts=None,
        triggered_actors=None,
    )

    rerank_chunks = [_chunk(f"art-{i}") for i in (5, 9, 10, 13, 14)]

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value={"art-5", "art-9", "art-10", "art-13", "art-14"},
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=rerank_chunks),
        ),
    ):
        chunks = await hybrid_retriever.hybrid_search("query", feature=feature)

    assert len(chunks) == 5
    assert all(c["selection_reason"] == "rule" for c in chunks)
