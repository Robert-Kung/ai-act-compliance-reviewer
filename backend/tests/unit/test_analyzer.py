"""Unit tests for Lane D analyzer changes — multi-language name, enum hints, multi-domain dedup."""

import hashlib

import pytest

from app.services.analyzer import (
    LEGAL_CONCEPTS_ENUM,
    TRIGGERED_ACTORS_ENUM,
    _normalize_enum_list,
    _LEGAL_CONCEPTS_LOOKUP,
    _TRIGGERED_ACTORS_LOOKUP,
    reduce_features,
    run_analyzer_on_chunk,
)
from app.services.chunker import DocumentChunk
from app.services.orchestrator import SystemFeature


# ---------- _normalize_enum_list ----------


class TestNormalizeEnumList:
    def test_canonical_values_pass_through(self):
        result = _normalize_enum_list(
            ["High-Risk AI System", "Biometric Identification"],
            _LEGAL_CONCEPTS_LOOKUP,
        )
        assert result == ["High-Risk AI System", "Biometric Identification"]

    def test_lowercase_input_normalises_to_canonical_case(self):
        result = _normalize_enum_list(
            ["high-risk ai system", "  HUMAN OVERSIGHT  "],
            _LEGAL_CONCEPTS_LOOKUP,
        )
        assert result == ["High-Risk AI System", "Human Oversight"]

    def test_unknown_values_are_dropped_silently(self):
        result = _normalize_enum_list(
            ["High-Risk AI System", "made-up-concept", "Quantum Supremacy"],
            _LEGAL_CONCEPTS_LOOKUP,
        )
        assert result == ["High-Risk AI System"]

    def test_dedup_preserves_first_seen_order(self):
        result = _normalize_enum_list(
            ["Human Oversight", "Biometric Identification", "human oversight"],
            _LEGAL_CONCEPTS_LOOKUP,
        )
        assert result == ["Human Oversight", "Biometric Identification"]

    def test_actor_enum_validates(self):
        assert _normalize_enum_list(
            ["PROVIDER", "deployer", "owner"], _TRIGGERED_ACTORS_LOOKUP
        ) == ["provider", "deployer"]

    def test_non_list_input_returns_empty(self):
        assert _normalize_enum_list(None, _LEGAL_CONCEPTS_LOOKUP) == []
        assert _normalize_enum_list("High-Risk AI System", _LEGAL_CONCEPTS_LOOKUP) == []

    def test_non_string_items_are_skipped(self):
        result = _normalize_enum_list(
            [123, None, "Human Oversight"], _LEGAL_CONCEPTS_LOOKUP
        )
        assert result == ["Human Oversight"]


# ---------- run_analyzer_on_chunk parsing (LLM mocked) ----------


def _make_chunk(text: str = "doc") -> DocumentChunk:
    return DocumentChunk(
        text=text,
        header_path="## Section",
        source_section="Section 1",
        raw_text_hash=hashlib.md5(text.encode()).hexdigest(),
    )


class _FakeMessage:
    def __init__(self, content: str):
        self.content = content


class _FakeChoice:
    def __init__(self, content: str):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content: str):
        self.choices = [_FakeChoice(content)]


class _FakeChatCompletions:
    def __init__(self, content: str):
        self._content = content
        self.last_kwargs: dict | None = None

    async def create(self, **kwargs):
        self.last_kwargs = kwargs
        return _FakeResponse(self._content)


class _FakeChat:
    def __init__(self, content: str):
        self.completions = _FakeChatCompletions(content)


class _FakeClient:
    def __init__(self, content: str):
        self.chat = _FakeChat(content)


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the LLM client + model with a fake that returns a canned JSON string."""
    def _install(json_content: str) -> _FakeClient:
        client = _FakeClient(json_content)
        monkeypatch.setattr("app.services.analyzer.get_llm_client", lambda: client)
        monkeypatch.setattr("app.services.analyzer.get_default_model", lambda: "fake-model")
        return client
    return _install


@pytest.mark.asyncio
async def test_chinese_input_preserves_original_name(fake_llm):
    """Model returns Chinese original_name; ASCII name lands in `name`."""
    fake_llm(
        '[{"name": "Facial Recognition", "original_name": "人臉辨識系統", '
        '"description": "Identifies people from CCTV.", '
        '"risk_domain": "biometrics", "capabilities": []}]'
    )
    features = await run_analyzer_on_chunk("doc text", _make_chunk())
    assert len(features) == 1
    assert features[0]["name"] == "Facial Recognition"
    assert features[0]["original_name"] == "人臉辨識系統"
    assert features[0]["risk_domain"] == "biometrics"


@pytest.mark.asyncio
async def test_original_name_defaults_to_name_when_absent(fake_llm):
    fake_llm(
        '[{"name": "Chatbot", "description": "talks", "risk_domain": "general_purpose"}]'
    )
    features = await run_analyzer_on_chunk("doc", _make_chunk())
    assert features[0]["original_name"] == "Chatbot"


@pytest.mark.asyncio
async def test_unknown_legal_concepts_and_actors_are_dropped(fake_llm):
    fake_llm(
        '[{"name": "Sys", "description": "d", "risk_domain": "general_purpose", '
        '"legal_concepts": ["High-Risk AI System", "fake_concept"], '
        '"triggered_actors": ["provider", "robot"]}]'
    )
    features = await run_analyzer_on_chunk("doc", _make_chunk())
    assert features[0]["legal_concepts"] == ["High-Risk AI System"]
    assert features[0]["triggered_actors"] == ["provider"]


@pytest.mark.asyncio
async def test_case_insensitive_legal_concepts_match(fake_llm):
    fake_llm(
        '[{"name": "Sys", "description": "d", "risk_domain": "general_purpose", '
        '"legal_concepts": ["human oversight", "BIOMETRIC IDENTIFICATION"], '
        '"triggered_actors": ["DEPLOYER"]}]'
    )
    features = await run_analyzer_on_chunk("doc", _make_chunk())
    assert features[0]["legal_concepts"] == ["Human Oversight", "Biometric Identification"]
    assert features[0]["triggered_actors"] == ["deployer"]


# ---------- reduce_features multi-domain invariant + union ----------


def _feat(
    name: str,
    risk_domain: str,
    *,
    legal_concepts: list[str] | None = None,
    triggered_actors: list[str] | None = None,
    capabilities: list[str] | None = None,
) -> SystemFeature:
    return SystemFeature(
        name=name,
        description="",
        risk_domain=risk_domain,
        capabilities=capabilities or [],
        annex_iii_ref="",
        article_50_applies=bool(capabilities),
        risk_indicators=[],
        source_section="",
        header_path="",
        raw_text_hash="",
        original_name=name,
        legal_concepts=legal_concepts or [],
        triggered_actors=triggered_actors or [],
    )


def test_same_name_two_domains_keeps_both_rows():
    feats = [
        _feat("Bio Scanner", "biometrics", legal_concepts=["Biometric Identification"]),
        _feat("Bio Scanner", "law_enforcement", legal_concepts=["High-Risk AI System"]),
    ]
    reduced, _ = reduce_features(feats)
    assert len(reduced) == 2
    domains = {f["risk_domain"] for f in reduced}
    assert domains == {"biometrics", "law_enforcement"}


def test_merge_within_domain_unions_legal_concepts_and_actors():
    feats = [
        _feat(
            "Chatbot",
            "general_purpose",
            legal_concepts=["Human Oversight"],
            triggered_actors=["provider"],
        ),
        _feat(
            "Chatbot",
            "general_purpose",
            legal_concepts=["Human Oversight", "Transparency Obligation"],
            triggered_actors=["deployer"],
        ),
    ]
    reduced, _ = reduce_features(feats)
    assert len(reduced) == 1
    # Order preserved: first-seen wins
    assert reduced[0]["legal_concepts"] == ["Human Oversight", "Transparency Obligation"]
    assert reduced[0]["triggered_actors"] == ["provider", "deployer"]


def test_enum_lookups_cover_full_enum():
    """Defensive — ensure no off-by-one in lookup maps."""
    assert set(_LEGAL_CONCEPTS_LOOKUP.values()) == set(LEGAL_CONCEPTS_ENUM)
    assert set(_TRIGGERED_ACTORS_LOOKUP.values()) == set(TRIGGERED_ACTORS_ENUM)
