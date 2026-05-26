"""Integration test for the Lane C 3-stage retrieval pipeline (tasks.md 3.5.4).

Exercises `app.services.retriever.run_retriever` end-to-end with stubbed
metadata_store + graph_retriever + vector_reranker layers. The goal is to
verify:

- 3-stage path (rule → graph → vector_rerank) returns properly tagged chunks
- Fallback path (rule+graph empty) → whole-KB vector_fallback
- Hard-fail (everything empty for a high-risk feature) raises
  RetrievalHardFailError per 3.5.3
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.orchestrator import LegalChunk, SystemFeature


def _make_feature(
    name: str = "Hiring Screener",
    risk_domain: str = "employment",
    legal_concepts: list[str] | None = None,
    triggered_actors: list[str] | None = None,
) -> SystemFeature:
    f: SystemFeature = {
        "name": name,
        "description": f"{name} description text",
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
        article=f"Article {node_id}",
        text="legal text",
        relevance_score=0.5,
        related_nodes=[],
        selection_reason=reason,
    )


@pytest.mark.asyncio
async def test_full_pipeline_three_stage_path():
    """Rule + graph produce ≥ 5 chunks → no fallback fires."""
    from app.services.retriever import run_retriever

    feature = _make_feature(
        legal_concepts=["Biometric Identification"],
        triggered_actors=["Provider"],
    )

    rerank_chunks = [_chunk(f"art-{i}") for i in (5, 9, 10, 13, 14, 26)]

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value={"art-5", "art-9", "art-13"},
        ),
        patch(
            "app.rag.graph_retriever.articles_for_concept",
            AsyncMock(return_value={"art-10"}),
        ),
        patch(
            "app.rag.graph_retriever.articles_for_actor",
            AsyncMock(return_value={"art-26"}),
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value={"art-14"}),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=rerank_chunks),
        ),
    ):
        result = await run_retriever([feature])

    chunks = result[feature["name"]]
    assert len(chunks) == 6
    # selection_reason is preserved end-to-end
    assert all("selection_reason" in c for c in chunks)


@pytest.mark.asyncio
async def test_full_pipeline_fallback_path():
    """Rule+graph union surfaces few chunks → fallback fires + merges."""
    from app.rag import hybrid_retriever
    from app.services.retriever import run_retriever

    feature = _make_feature(
        risk_domain="general_purpose",
        legal_concepts=[],
        triggered_actors=[],
    )

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value=set(),  # general_purpose has no rule baseline
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=[]),
        ),
        patch.object(
            hybrid_retriever,
            "_vector_fallback",
            AsyncMock(
                return_value=[
                    LegalChunk(
                        node_id="art-50",
                        article="Article 50",
                        text="t",
                        relevance_score=0.4,
                        related_nodes=[],
                        selection_reason="vector_fallback",
                    ),
                    LegalChunk(
                        node_id="art-52",
                        article="Article 52",
                        text="t",
                        relevance_score=0.3,
                        related_nodes=[],
                        selection_reason="vector_fallback",
                    ),
                ]
            ),
        ),
    ):
        result = await run_retriever([feature])

    chunks = result[feature["name"]]
    assert len(chunks) == 2
    assert all(c["selection_reason"] == "vector_fallback" for c in chunks)


@pytest.mark.asyncio
async def test_hard_fail_when_all_empty_for_high_risk_feature():
    """3.5.3: rule + graph + fallback all empty for high-risk → RetrievalHardFailError."""
    from app.rag import hybrid_retriever
    from app.services.retriever import RetrievalHardFailError, run_retriever

    feature = _make_feature(risk_domain="biometrics")

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value=set(),  # simulate metadata gap
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=[]),
        ),
        patch.object(
            hybrid_retriever, "_vector_fallback", AsyncMock(return_value=[])
        ),
        pytest.raises(RetrievalHardFailError),
    ):
        await run_retriever([feature])


@pytest.mark.asyncio
async def test_general_purpose_zero_chunks_is_soft_warn_not_raise():
    """General-purpose with zero chunks should not raise (soft warn only)."""
    from app.rag import hybrid_retriever
    from app.services.retriever import run_retriever

    feature = _make_feature(risk_domain="general_purpose")

    with (
        patch(
            "app.rag.metadata_store.required_articles",
            return_value=set(),
        ),
        patch(
            "app.rag.graph_retriever.expand_from_articles",
            AsyncMock(return_value=set()),
        ),
        patch(
            "app.rag.vector_reranker.rerank",
            AsyncMock(return_value=[]),
        ),
        patch.object(
            hybrid_retriever, "_vector_fallback", AsyncMock(return_value=[])
        ),
    ):
        result = await run_retriever([feature])

    assert result[feature["name"]] == []
