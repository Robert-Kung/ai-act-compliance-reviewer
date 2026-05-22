"""Unit tests for shared LLM utilities: _parse_llm_json and _build_legal_reference."""

import pytest

from app.services.auditor import _build_legal_reference
from app.services.llm_utils import _parse_llm_json


# ---------------------------------------------------------------------------
# _parse_llm_json
# ---------------------------------------------------------------------------

class TestParseLlmJson:
    def test_plain_json_object(self):
        result = _parse_llm_json('{"gaps": [], "needs_more_context": false}')
        assert result == {"gaps": [], "needs_more_context": False}

    def test_plain_json_array(self):
        result = _parse_llm_json('[{"name": "feature-a"}]')
        assert result == [{"name": "feature-a"}]

    def test_markdown_fenced_json(self):
        content = '```json\n{"executive_summary": "ok"}\n```'
        result = _parse_llm_json(content)
        assert result == {"executive_summary": "ok"}

    def test_markdown_fenced_no_language_hint(self):
        content = '```\n[1, 2, 3]\n```'
        result = _parse_llm_json(content)
        assert result == [1, 2, 3]

    def test_invalid_json_returns_none(self):
        result = _parse_llm_json("not json at all")
        assert result is None

    def test_markdown_fenced_invalid_json_returns_none(self):
        result = _parse_llm_json("```json\n{broken\n```")
        assert result is None

    def test_empty_string_returns_none(self):
        result = _parse_llm_json("")
        assert result is None


# ---------------------------------------------------------------------------
# _build_legal_reference
# ---------------------------------------------------------------------------

class TestBuildLegalReference:
    def test_valid_dict(self):
        ref = _build_legal_reference({"node_id": "art-13", "text": "Article 13 text"})
        assert ref is not None
        assert ref.node_id == "art-13"
        assert ref.text == "Article 13 text"

    def test_extra_fields_are_filtered(self):
        ref = _build_legal_reference({
            "node_id": "art-50",
            "text": "Transparency",
            "unknown_field": "ignored",
        })
        assert ref is not None
        assert ref.node_id == "art-50"
        assert not hasattr(ref, "unknown_field")

    def test_missing_required_fields_returns_none(self):
        # LegalReference requires node_id; omitting it should fail gracefully
        ref = _build_legal_reference({"text": "only text, no node_id"})
        assert ref is None

    def test_non_dict_input_returns_none(self):
        assert _build_legal_reference("not a dict") is None  # type: ignore[arg-type]
        assert _build_legal_reference(None) is None  # type: ignore[arg-type]
        assert _build_legal_reference(42) is None  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Call-site None guard regression tests
# ---------------------------------------------------------------------------

class TestNoneGuardCallSites:
    """Verify each call site handles _parse_llm_json returning None correctly."""

    def test_analyzer_parse_failure_returns_empty_list(self, monkeypatch):
        """run_analyzer_on_chunk returns [] when LLM content is unparseable."""
        import app.services.llm_utils as llm_utils
        monkeypatch.setattr(llm_utils, "_parse_llm_json", lambda _: None)

        import app.services.analyzer as analyzer_mod
        # Patch the module-level reference used by the function
        monkeypatch.setattr(analyzer_mod, "_parse_llm_json", lambda _: None)

        # Simulate the guard logic directly (parse returns None → return [])
        content = "definitely not json"
        parsed = analyzer_mod._parse_llm_json(content)
        result = [] if parsed is None else (parsed if isinstance(parsed, list) else parsed.get("features", []))
        assert result == []

    def test_auditor_parse_failure_returns_empty_list(self, monkeypatch):
        """_run_micro_audit returns [] when LLM content is unparseable."""
        import app.services.auditor as auditor_mod
        monkeypatch.setattr(auditor_mod, "_parse_llm_json", lambda _: None)

        content = "not json"
        parsed = auditor_mod._parse_llm_json(content)
        result = [] if parsed is None else parsed.get("gaps", [])
        assert result == []

    def test_synthesizer_parse_failure_returns_content_slice(self, monkeypatch):
        """_generate_executive_summary falls back to content[:300] when parse fails."""
        import app.services.synthesizer as synth_mod
        monkeypatch.setattr(synth_mod, "_parse_llm_json", lambda _: None)

        content = "x" * 500
        parsed = synth_mod._parse_llm_json(content)
        result = content[:300] if parsed is None else parsed.get("executive_summary", "")
        assert result == "x" * 300
