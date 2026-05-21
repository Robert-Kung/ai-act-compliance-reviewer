"""Unit tests for document intake: pre-flight check, StructureAwareChunker, Reduce, Schema Validator."""

import pytest

from app.services.chunker import DocumentChunk, StructureAwareChunker, enrich_chunk
from app.services.analyzer import reduce_features
from app.services.orchestrator import SystemFeature


class TestStructureAwareChunker:
    def setup_method(self):
        self.chunker = StructureAwareChunker()

    def test_markdown_splits_at_headers(self):
        md = "# Title\n\n## Section A\n\nContent A here with enough text.\n\n## Section B\n\nContent B here with enough text."
        chunks = self.chunker.split(md, "doc.md")
        assert len(chunks) >= 2
        assert any("Section A" in c.header_path for c in chunks)
        assert any("Section B" in c.header_path for c in chunks)

    def test_markdown_header_path_populated(self):
        md = "## Architecture\n\n### AI Components\n\nThis section describes AI components in detail."
        chunks = self.chunker.split(md, "doc.md")
        assert len(chunks) >= 1
        assert "Architecture" in chunks[0].header_path or "AI Components" in chunks[0].header_path

    def test_txt_falls_back_to_fixed_chunking(self):
        text = "A" * 5000  # Long text with no headers
        chunks = self.chunker.split(text, "doc.txt")
        assert len(chunks) >= 3  # Should be split into multiple chunks
        for chunk in chunks:
            assert chunk.header_path == ""
            assert chunk.source_section == ""

    def test_fixed_chunk_size_respected(self):
        text = "word " * 2000  # ~10000 chars
        chunks = self.chunker.split(text, "doc.txt")
        for chunk in chunks:
            assert len(chunk.text) <= 1500 + 200 + 100  # chunk_size + overlap + buffer

    def test_raw_text_hash_populated(self):
        md = "## Section\n\nSome content here that is long enough to pass filters."
        chunks = self.chunker.split(md, "doc.md")
        assert all(len(c.raw_text_hash) == 32 for c in chunks)  # MD5 is 32 hex chars

    def test_empty_text_returns_empty_or_fallback(self):
        chunks = self.chunker.split("", "doc.md")
        # Either empty or a single empty-ish chunk — both are valid
        assert isinstance(chunks, list)


class TestContextEnrichment:
    def test_enrichment_adds_document_prefix(self):
        chunk = DocumentChunk(
            text="The AI system processes resumes.",
            header_path="## HR Systems > ### Screening",
            source_section="HR Systems",
            raw_text_hash="abc123",
        )
        enriched = enrich_chunk(chunk, "arch-doc.md")
        assert enriched.startswith("[Document: arch-doc.md]")
        assert "The AI system processes resumes." in enriched

    def test_enrichment_includes_section_path(self):
        chunk = DocumentChunk(
            text="Content here.",
            header_path="## Architecture",
            source_section="Architecture",
            raw_text_hash="def456",
        )
        enriched = enrich_chunk(chunk, "design.md")
        assert "[Section: Architecture]" in enriched
        assert "[Path: ## Architecture]" in enriched

    def test_raw_text_hash_unchanged(self):
        chunk = DocumentChunk(
            text="Original text.",
            header_path="",
            source_section="",
            raw_text_hash="original_hash_value",
        )
        enrich_chunk(chunk, "doc.md")
        # Hash must be computed from original text, not enriched text
        assert chunk.raw_text_hash == "original_hash_value"


class TestReduceFeatures:
    def _make_feature(self, name, risk_domain, capabilities=None, ri=None, ip="") -> SystemFeature:
        f = SystemFeature(
            name=name,
            description="desc",
            risk_domain=risk_domain,
            capabilities=capabilities or [],
            annex_iii_ref="",
            article_50_applies=bool(capabilities),
            risk_indicators=ri or [],
            source_section="",
            header_path="",
            raw_text_hash="hash",
        )
        f["_intended_purpose"] = ip  # type: ignore[literal-required]
        return f

    def test_dedup_same_name_and_domain(self):
        f1 = self._make_feature("CV Screener", "employment", ["human_interaction"])
        f2 = self._make_feature("CV Screener", "employment", ["synthetic_generation"])
        features, _ = reduce_features([f1, f2])
        assert len(features) == 1
        assert set(features[0]["capabilities"]) == {"human_interaction", "synthetic_generation"}

    def test_different_domain_not_deduped(self):
        f1 = self._make_feature("Analyzer", "employment")
        f2 = self._make_feature("Analyzer", "biometrics")
        features, _ = reduce_features([f1, f2])
        assert len(features) == 2

    def test_annex_iii_features_sorted_first(self):
        f_general = self._make_feature("Logger", "general_purpose")
        f_employment = self._make_feature("CV Screener", "employment")
        f_biometrics = self._make_feature("Face ID", "biometrics")
        features, _ = reduce_features([f_general, f_employment, f_biometrics])
        domains = [f["risk_domain"] for f in features]
        assert domains.index("general_purpose") > domains.index("employment")
        assert domains.index("general_purpose") > domains.index("biometrics")

    def test_general_purpose_with_caps_before_without(self):
        f_no_caps = self._make_feature("Logger", "general_purpose")
        f_with_caps = self._make_feature("Chatbot", "general_purpose", ["human_interaction"])
        features, _ = reduce_features([f_no_caps, f_with_caps])
        names = [f["name"] for f in features]
        assert names.index("Chatbot") < names.index("Logger")

    def test_intended_purpose_extracted(self):
        f = self._make_feature("System", "employment", ip="Automates hiring decisions")
        _, ip = reduce_features([f])
        assert ip == "Automates hiring decisions"

    def test_invalid_risk_domain_remapped(self):
        f = self._make_feature("Finance AI", "finance_sector")  # not a valid domain
        features, _ = reduce_features([f])
        assert features[0]["risk_domain"] == "general_purpose"
