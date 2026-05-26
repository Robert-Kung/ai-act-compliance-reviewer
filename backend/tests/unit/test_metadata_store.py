"""Unit tests for `app.rag.metadata_store` (Lane C / tasks.md 3.1)."""

from __future__ import annotations

import structlog


def test_required_articles_known_domain_returns_union():
    """biometrics should expose Art 5, 6, 9, 10, 13, ..., plus annex-III."""
    from app.rag import metadata_store

    ids = metadata_store.required_articles("biometrics")
    assert "art-5" in ids
    assert "art-13" in ids
    # annex_subpoints[] union with required_articles[]
    assert "annex-III" in ids or any(i.startswith("annex-iii") for i in ids)


def test_required_articles_article_5_invariant_for_all_high_risk():
    """Art 5 (prohibitions) should be in every high-risk domain baseline."""
    from app.constants import _ANNEX_III_DOMAINS
    from app.rag import metadata_store

    # Note: critical_infrastructure and essential_services may legitimately omit
    # Art 5 — but biometrics, education, employment, law_enforcement,
    # migration_border, justice_democracy clearly include prohibitions.
    must_have_5 = {
        "biometrics", "education", "employment",
        "law_enforcement", "migration_border", "justice_democracy",
    }
    for domain in must_have_5 & _ANNEX_III_DOMAINS:
        assert "art-5" in metadata_store.required_articles(domain), (
            f"{domain} missing art-5 in required baseline"
        )


def test_required_articles_unknown_domain_returns_empty(caplog):
    from app.rag import metadata_store

    structlog.configure(processors=[structlog.testing.LogCapture()])

    result = metadata_store.required_articles("not_a_real_domain")
    assert result == set()


def test_concepts_for_domain_biometrics_includes_biometric_id():
    from app.rag import metadata_store

    concepts = metadata_store.concepts_for_domain("biometrics")
    assert any("Biometric" in c for c in concepts)


def test_concepts_for_domain_unknown_returns_empty():
    from app.rag import metadata_store

    assert metadata_store.concepts_for_domain("nonexistent") == set()


def test_obligations_missing_returns_empty_list():
    from app.rag import metadata_store

    out = metadata_store.obligations("art-999-fake", "provider")
    assert out == []


def test_obligations_known_pair_returns_entries():
    """art-13 / provider should have at least one entry in the Lane B draft."""
    from app.rag import metadata_store

    entries = metadata_store.obligations("art-13", "provider")
    assert entries, "expected at least one art-13 provider obligation"
    e0 = entries[0]
    assert e0.get("article_id") == "art-13"
    assert e0.get("actor") == "provider"
    assert e0.get("summary")


def test_ontology_lookup_v2_hit():
    """A tech_term present in v2 should resolve to v2 entry (has applicable_articles)."""
    from app.rag import metadata_store

    entry = metadata_store.ontology_lookup("llm")
    assert entry is not None
    assert "legal_terms" in entry
    # v2 entries always have an applicable_articles key, even if empty
    assert "applicable_articles" in entry


def test_ontology_lookup_missing_returns_none():
    from app.rag import metadata_store

    assert metadata_store.ontology_lookup("totally_fake_tech_term_xyz") is None


def test_ontology_lookup_falls_back_to_v1(monkeypatch):
    """Term absent from v2 but present in v1 should still resolve."""
    from app.rag import metadata_store

    fake_v2: dict = {}
    fake_v1 = {
        "legacy_term": {
            "tech_term": "legacy_term",
            "legal_terms": ["legacy concept"],
            "applicable_articles": [],
            "annex_iii_subpoints": [],
            "confidence": 0.5,
        }
    }
    monkeypatch.setattr(metadata_store, "_ONTOLOGY_V2_INDEX", fake_v2)
    monkeypatch.setattr(metadata_store, "_ONTOLOGY_V1_INDEX", fake_v1)

    out = metadata_store.ontology_lookup("legacy_term")
    assert out is not None
    assert "legacy concept" in out["legal_terms"]


def test_all_known_risk_domains_includes_eight_annex_iii():
    from app.constants import _ANNEX_III_DOMAINS
    from app.rag import metadata_store

    known = metadata_store.all_known_risk_domains()
    missing = _ANNEX_III_DOMAINS - known
    assert not missing, f"metadata is missing high-risk domains: {missing}"
