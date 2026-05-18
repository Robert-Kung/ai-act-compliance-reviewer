"""Unit tests for the EU AI Act XHTML ingestion pipeline parser."""

import pytest
from pathlib import Path

from app.rag.ingestion import (
    EUAIActIngestionPipeline,
    _extract_references,
    _extract_actors,
    _extract_concepts,
    _clean,
)

# Path to real downloaded source
_SOURCE = Path(__file__).parent.parent.parent / "data" / "eu_ai_act" / "eu_ai_act_oj.xhtml"


class TestHelpers:
    def test_clean_removes_nbsp(self):
        assert _clean("hello\u00a0world") == "hello world"

    def test_clean_collapses_whitespace(self):
        assert _clean("  foo   bar  ") == "foo bar"

    def test_extract_references_article(self):
        refs = _extract_references("See Article 6 and Article 10(1).")
        assert "art-6" in refs
        assert "art-10" in refs

    def test_extract_references_annex(self):
        refs = _extract_references("As listed in Annex III and Annex IV.")
        assert "annex-III" in refs
        assert "annex-IV" in refs

    def test_extract_references_range(self):
        refs = _extract_references("Articles 8 to 11 shall apply.")
        for n in range(8, 12):
            assert f"art-{n}" in refs

    def test_extract_actors(self):
        text = "Providers and deployers shall ensure compliance."
        actors = _extract_actors(text)
        assert "Provider" in actors
        assert "Deployer" in actors

    def test_extract_actors_empty(self):
        assert _extract_actors("No actors here.") == []

    def test_extract_concepts_high_risk(self):
        text = "Requirements for high-risk AI systems include a risk management system."
        concepts = _extract_concepts(text)
        assert "High-Risk AI System" in concepts
        assert "Risk Management System" in concepts

    def test_extract_concepts_gpai(self):
        text = "General-purpose AI models with systemic risk."
        concepts = _extract_concepts(text)
        assert "General-Purpose AI Model" in concepts
        assert "Systemic Risk" in concepts


@pytest.mark.skipif(not _SOURCE.exists(), reason="OJ XHTML not downloaded")
class TestParser:
    """Integration-style tests against the real EU AI Act XHTML."""

    @pytest.fixture(scope="class")
    def chunks(self):
        pipeline = EUAIActIngestionPipeline(_SOURCE)
        return pipeline.parse()

    def test_chunk_count(self, chunks):
        assert len(chunks) >= 500, "Expected at least 500 chunks from full document"

    def test_has_articles(self, chunks):
        articles = [c for c in chunks if c.metadata.level == "article"]
        assert len(articles) >= 100

    def test_has_paragraphs(self, chunks):
        paras = [c for c in chunks if c.metadata.level == "paragraph"]
        assert len(paras) >= 400

    def test_has_chapters(self, chunks):
        chaps = [c for c in chunks if c.metadata.level == "chapter"]
        assert len(chaps) == 13

    def test_has_annexes(self, chunks):
        annexes = [c for c in chunks if c.metadata.level == "annex"]
        assert len(annexes) == 13

    def test_article_50_present(self, chunks):
        art50 = next((c for c in chunks if c.metadata.chunk_id == "art-50"), None)
        assert art50 is not None
        assert "Transparency" in art50.metadata.title
        assert "Provider" in art50.actors or "Deployer" in art50.actors

    def test_article_references_populated(self, chunks):
        articles_with_refs = [
            c for c in chunks
            if c.metadata.level == "article" and len(c.references) > 0
        ]
        assert len(articles_with_refs) > 50, "Most articles should cross-reference others"

    def test_concepts_extracted(self, chunks):
        articles_with_concepts = [
            c for c in chunks
            if c.metadata.level == "article" and len(c.concepts) > 0
        ]
        assert len(articles_with_concepts) > 20

    def test_no_empty_article_text(self, chunks):
        empty = [c for c in chunks if c.metadata.level == "article" and not c.text.strip()]
        assert len(empty) == 0, f"Articles with empty text: {[c.metadata.chunk_id for c in empty]}"

    def test_definitions_extracted(self, chunks):
        defs = [c for c in chunks if c.metadata.level == "definition"]
        assert len(defs) >= 60, f"Expected 60+ definitions, got {len(defs)}"

    def test_definition_has_term(self, chunks):
        defs = [c for c in chunks if c.metadata.level == "definition"]
        with_terms = [d for d in defs if d.metadata.term and "definition-" not in d.metadata.term]
        assert len(with_terms) >= 50, "Most definitions should have extracted terms"

    def test_definition_ai_system(self, chunks):
        ai_def = next(
            (c for c in chunks if c.metadata.level == "definition" and c.metadata.term == "AI system"),
            None,
        )
        assert ai_def is not None
        assert "machine-based system" in ai_def.text

    def test_art16_list_items(self, chunks):
        art16_items = [
            c for c in chunks
            if c.metadata.article_id == "art-16" and c.metadata.level == "paragraph"
        ]
        assert len(art16_items) >= 10, f"Art.16 should have 10+ list items, got {len(art16_items)}"

    def test_annex_references_in_articles(self, chunks):
        articles_ref_annex = [
            c for c in chunks
            if c.metadata.level == "article"
            and any(r.startswith("annex-") for r in c.references)
        ]
        assert len(articles_ref_annex) > 10, "Many articles should reference annexes"
