"""Unit tests for Lane D auditor changes — obligations context + soft-degrade."""

from __future__ import annotations

import logging
import sys
import types
from typing import Any

import pytest
import structlog

from app.services import auditor
from app.services.auditor import (
    _article_id_for_chunk,
    _build_obligations_context,
)
from app.services.orchestrator import LegalChunk, SystemFeature


class _CapturingLogger:
    """Drop-in replacement for `auditor._log` that records warning() calls."""

    def __init__(self):
        self.warnings: list[tuple[str, dict[str, Any]]] = []
        self.infos: list[tuple[str, dict[str, Any]]] = []

    def warning(self, event: str, **kw: Any) -> None:
        self.warnings.append((event, kw))

    def info(self, event: str, **kw: Any) -> None:
        self.infos.append((event, kw))

    def error(self, event: str, **kw: Any) -> None:
        self.warnings.append((event, kw))


@pytest.fixture
def log_capture(monkeypatch):
    cap = _CapturingLogger()
    monkeypatch.setattr(auditor, "_log", cap)
    return cap


def _chunk(node_id: str, text: str = "First paragraph.\n\nSecond paragraph.") -> LegalChunk:
    return LegalChunk(
        node_id=node_id,
        article="Article",
        text=text,
        relevance_score=0.5,
        related_nodes=[],
    )


def _feature(
    *,
    name: str = "Chatbot",
    actors: list[str] | None = None,
) -> SystemFeature:
    return SystemFeature(
        name=name,
        description="d",
        risk_domain="general_purpose",
        capabilities=[],
        annex_iii_ref="",
        article_50_applies=False,
        risk_indicators=[],
        source_section="",
        header_path="",
        raw_text_hash="",
        triggered_actors=actors if actors is not None else ["provider"],
    )


class _FakeMetadataStore:
    """Stand-in for `app.rag.metadata_store` used by _lookup_obligations()."""

    def __init__(self, data: dict[tuple[str, str], list[dict[str, Any]]]):
        self._data = data
        self.calls: list[tuple[str, str]] = []

    def obligations(self, article_id: str, actor: str):
        self.calls.append((article_id, actor))
        return self._data.get((article_id, actor), [])


@pytest.fixture
def install_metadata_store(monkeypatch):
    """Install a fake `app.rag.metadata_store` into sys.modules for the test."""
    def _install(data: dict[tuple[str, str], list[dict[str, Any]]]) -> _FakeMetadataStore:
        fake = _FakeMetadataStore(data)
        rag_pkg = sys.modules.get("app.rag")
        if rag_pkg is None:
            rag_pkg = types.ModuleType("app.rag")
            monkeypatch.setitem(sys.modules, "app.rag", rag_pkg)
        # Module object so the `from app.rag import metadata_store` import resolves.
        ms_mod = types.ModuleType("app.rag.metadata_store")
        ms_mod.obligations = fake.obligations  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "app.rag.metadata_store", ms_mod)
        monkeypatch.setattr(rag_pkg, "metadata_store", ms_mod, raising=False)
        return fake
    return _install


@pytest.fixture
def remove_metadata_store(monkeypatch):
    """Force the obligation lookup to behave as if no metadata_store is available.

    Cannot just delete from sys.modules because the real module may already be
    importable (Lane C lands separately). Patch the helper to return [] instead.
    """
    monkeypatch.setattr(auditor, "_lookup_obligations", lambda article_id, actor: [])


# ---------- _article_id_for_chunk ----------


class TestArticleIdForChunk:
    def test_bare_article_id_returned_verbatim(self):
        assert _article_id_for_chunk(_chunk("art-13")) == "art-13"

    def test_paragraph_suffix_stripped(self):
        # Production ingestion emits `art-{id}-p{n}` (ingestion.py:196).
        assert _article_id_for_chunk(_chunk("art-13-p2")) == "art-13"

    def test_point_suffix_stripped(self):
        # Production ingestion emits `art-{id}-pt-{label}` (ingestion.py:326).
        assert _article_id_for_chunk(_chunk("art-5-pt-1a")) == "art-5"

    def test_definition_suffix_stripped(self):
        # Production ingestion emits `art-{id}-def-{n}` (ingestion.py:238).
        assert _article_id_for_chunk(_chunk("art-5-def-1")) == "art-5"

    def test_article_id_payload_wins_over_node_id(self):
        # vector_reranker / hybrid_retriever now plumb `article_id` from Qdrant
        # payload. When present it MUST be preferred over chunk_id parsing.
        chunk = _chunk("art-99-p7")
        chunk["article_id"] = "art-99"
        assert _article_id_for_chunk(chunk) == "art-99"

    def test_annex_subpoint_returned_verbatim(self):
        # Annex subpoint chunk_ids (annex-iii-1) ARE the obligations key.
        assert _article_id_for_chunk(_chunk("annex-iii-1")) == "annex-iii-1"

    def test_empty_node_id(self):
        chunk = _chunk("")
        assert _article_id_for_chunk(chunk) == ""


# ---------- _build_obligations_context ----------


class TestBuildObligationsContext:
    def test_obligation_entries_used_when_present(self, install_metadata_store, log_capture):
        fake = install_metadata_store({
            ("art-13", "provider"): [
                {"id": "art-13-provider-1", "summary": "Provide clear transparency notices."},
            ],
        })
        feature = _feature(actors=["provider"])
        chunks = [_chunk("art-13", "Article 13 text...")]
        ctx = _build_obligations_context(feature, chunks)
        assert "art-13-provider-1" in ctx
        assert "Provide clear transparency notices." in ctx
        assert "no_obligation_entry" not in ctx
        assert ("art-13", "provider") in fake.calls
        # No warning when obligations were found
        assert not any(event == "obligations_missing" for event, _ in log_capture.warnings)

    def test_missing_obligation_falls_back_to_chunk_text_and_warns(
        self, install_metadata_store, log_capture
    ):
        # Empty data → every lookup misses
        install_metadata_store({})
        feature = _feature(actors=["provider", "deployer"])
        chunk = _chunk("art-99", "Fallback first paragraph.\n\nIgnored second.")
        ctx = _build_obligations_context(feature, [chunk])
        assert "Fallback first paragraph." in ctx
        assert "Ignored second." not in ctx  # only first paragraph used
        assert "(no_obligation_entry)" in ctx
        events = [event for event, _ in log_capture.warnings]
        assert "obligations_missing" in events
        # And the article_id is carried in the structured event
        kw = next(kw for event, kw in log_capture.warnings if event == "obligations_missing")
        assert kw.get("article_id") == "art-99"

    def test_unique_article_per_chunk_first_seen_order(self, install_metadata_store):
        fake = install_metadata_store({
            ("art-13", "provider"): [{"id": "x1", "summary": "First obligation."}],
            ("art-5", "provider"): [{"id": "y1", "summary": "Second obligation."}],
        })
        feature = _feature(actors=["provider"])
        chunks = [
            _chunk("art-13-para-1"),
            _chunk("art-13-para-2"),  # dedup — already seen art-13
            _chunk("art-5-para-1"),
        ]
        ctx = _build_obligations_context(feature, chunks)
        # art-13 line appears before art-5 line (retrieval-rank order)
        idx_13 = ctx.find("First obligation.")
        idx_5 = ctx.find("Second obligation.")
        assert 0 <= idx_13 < idx_5
        # Only 2 distinct lookups for (article, actor)
        assert fake.calls == [("art-13", "provider"), ("art-5", "provider")]

    def test_no_metadata_store_module_softdegrades(self, remove_metadata_store, log_capture):
        feature = _feature(actors=["provider"])
        chunk = _chunk("art-13", "Fallback text body.")
        ctx = _build_obligations_context(feature, [chunk])
        assert "Fallback text body." in ctx
        # Pipeline didn't crash; warning was emitted
        events = [event for event, _ in log_capture.warnings]
        assert "obligations_missing" in events

    def test_empty_actors_uses_full_enum_fallback(self, install_metadata_store):
        fake = install_metadata_store({
            ("art-13", "deployer"): [{"id": "z1", "summary": "Deployer must."}],
        })
        feature = _feature(actors=[])
        chunks = [_chunk("art-13")]
        ctx = _build_obligations_context(feature, chunks)
        # Should have queried all 4 canonical actors for art-13
        queried_actors = {a for (_, a) in fake.calls}
        assert queried_actors == {"provider", "deployer", "user", "authority"}
        assert "Deployer must." in ctx
