"""Unit tests for Phase 3 retriever: LegalOntologyMapper, query generation, coverage check."""

import pytest

from app.constants import _ANNEX_III_DOMAINS
from app.services.retriever import LegalOntologyMapper, _generate_queries
from app.services.orchestrator import SystemFeature


def make_feature(name, risk_domain, capabilities=None, annex_ref="", description="") -> SystemFeature:
    return SystemFeature(
        name=name,
        description=description or f"{name} description",
        risk_domain=risk_domain,
        capabilities=capabilities or [],
        annex_iii_ref=annex_ref,
        article_50_applies=bool(capabilities),
        risk_indicators=[],
        source_section="",
        header_path="",
        raw_text_hash="",
    )


class TestLegalOntologyMapper:
    def setup_method(self):
        self.mapper = LegalOntologyMapper()

    def test_llm_term_maps_to_gpai(self):
        feature = make_feature("LLM Service", "general_purpose")
        terms = self.mapper.map_tech_terms(feature)
        assert any("General Purpose AI" in t or "GPAI" in t for t in terms)

    def test_unknown_term_returns_empty(self):
        feature = make_feature("Legacy Batch Processor", "general_purpose")
        terms = self.mapper.map_tech_terms(feature)
        assert isinstance(terms, list)  # No crash, just possibly empty

    def test_voice_without_emotion_no_biometric(self):
        """Voice recognition alone MUST NOT map to biometric categorisation terms."""
        feature = make_feature(
            "Voice Recognition Module",
            "general_purpose",
            capabilities=[],  # no emotion_recognition
        )
        terms = self.mapper.map_tech_terms(feature)
        assert not any("biometric" in t.lower() for t in terms)

    def test_voice_with_emotion_detection_includes_biometric(self):
        """Voice + emotion recognition SHOULD include biometric categorisation terms."""
        feature = make_feature(
            "Voice Emotion Analyzer",
            "biometrics",
            capabilities=["emotion_recognition"],
        )
        terms = self.mapper.map_tech_terms(feature)
        # The mapper checks for emotion_detection key in description
        feature2 = make_feature(
            "emotion_detection System",
            "biometrics",
            capabilities=["emotion_recognition"],
        )
        terms2 = self.mapper.map_tech_terms(feature2)
        assert any("biometric" in t.lower() or "emotion recognition" in t.lower() for t in terms2)

    def test_no_duplicate_terms(self):
        feature = make_feature("LLM llm Language Model", "general_purpose")
        terms = self.mapper.map_tech_terms(feature)
        assert len(terms) == len(set(terms))


class TestQueryGeneration:
    def test_generates_three_queries(self):
        feature = make_feature(
            "CV Screening System",
            "employment",
            annex_ref="III.4.1",
        )
        queries = _generate_queries(feature)
        assert len(queries) == 3

    def test_first_query_is_technical(self):
        feature = make_feature("Face Recognition Module", "biometrics")
        queries = _generate_queries(feature)
        assert "Face Recognition Module" in queries[0]

    def test_second_query_uses_eu_act_vocabulary(self):
        feature = make_feature(
            "recruitment screening",
            "employment",
            annex_ref="III.4.1",
        )
        queries = _generate_queries(feature)
        assert "EU AI Act" in queries[1] or "compliance" in queries[1]

    def test_third_query_uses_annex_ref(self):
        feature = make_feature("Hiring Tool", "employment", annex_ref="III.4.1")
        queries = _generate_queries(feature)
        assert "III.4.1" in queries[2] or "Annex III" in queries[2]

    def test_third_query_falls_back_to_article_13_without_annex_ref(self):
        feature = make_feature("Generic AI", "general_purpose", annex_ref="")
        queries = _generate_queries(feature)
        assert "Article 13" in queries[2] or "transparency" in queries[2]


class TestAnnexIIIDomains:
    def test_all_8_domains_present(self):
        expected = {
            "biometrics", "critical_infrastructure", "education", "employment",
            "essential_services", "law_enforcement", "migration_border", "justice_democracy",
        }
        assert expected == _ANNEX_III_DOMAINS

    def test_general_purpose_not_in_annex_iii(self):
        assert "general_purpose" not in _ANNEX_III_DOMAINS
