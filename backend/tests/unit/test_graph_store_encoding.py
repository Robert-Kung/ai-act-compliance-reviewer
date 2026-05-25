"""Unit tests for Neo4j encoding defensive guards (Lane A, 1.2)."""

import pytest

from app.rag.graph_store import _check_surrogates
from app.rag.ingestion import _clean


class TestSurrogateGuards:
    def test_clean_passes_em_dash(self):
        # U+2014 is a normal BMP character; must round-trip without raising.
        text = "Article 50 — Transparency obligations"
        out = _clean(text)
        assert "Transparency" in out
        assert all(not (0xD800 <= ord(c) <= 0xDFFF) for c in out)

    def test_clean_passes_curly_quotes(self):
        # Workers' management uses U+2019; standard BMP, must not raise.
        out = _clean("Employment, workers’ management")
        assert "workers" in out

    def test_clean_rejects_lone_surrogate(self):
        bad = "valid text \ud83d more text"  # lone high surrogate
        with pytest.raises(ValueError, match="surrogate"):
            _clean(bad)

    def test_check_surrogates_passes_clean_strings(self):
        # Should NOT raise.
        _check_surrogates(
            title="Article 13 — Transparency",
            text="Providers' obligations",
            name=None,
        )

    def test_check_surrogates_rejects_surrogate_in_title(self):
        with pytest.raises(ValueError, match="surrogate"):
            _check_surrogates(title="bad \udcfa title")

    def test_check_surrogates_identifies_property_name(self):
        with pytest.raises(ValueError, match="text"):
            _check_surrogates(title="ok", text="bad \udcfa value")

    def test_check_surrogates_skips_none(self):
        # parent_id is often None for top-level annexes — must not crash.
        _check_surrogates(parent_id=None, title="Annex III")
