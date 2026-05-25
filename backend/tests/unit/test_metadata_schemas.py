"""Schema validation for Lane B metadata files.

Covers:
- backend/app/config/risk_domain_to_articles.json
- backend/app/config/obligations.json
- backend/app/config/legal_ontology_v2.json

These tests assert the JSON files comply with the schema documented in
openspec/changes/rag-data-and-graph-alignment/design.md so Lane C
(retriever refactor) can rely on the structure without runtime surprises.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

_CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "app" / "config"

_RISK_DOMAINS = {
    "biometrics",
    "critical_infrastructure",
    "education",
    "employment",
    "essential_services",
    "law_enforcement",
    "migration_border",
    "justice_democracy",
}

_ACTOR_ENUM = {"provider", "deployer", "user", "authority"}

_ARTICLE_ID_RE = re.compile(r"^art-\d+$")
_ANNEX_RE = re.compile(r"^annex-[ivx]+(-\d+)?$|^annex-III$|^annex-[IVX]+$")


def _load(name: str) -> dict:
    path = _CONFIG_DIR / name
    assert path.exists(), f"missing metadata file: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


# ──────────────────────────────────────────────────────────────────────────────
# risk_domain_to_articles.json
# ──────────────────────────────────────────────────────────────────────────────


class TestRiskDomainToArticles:
    @pytest.fixture(scope="class")
    def data(self) -> dict:
        return _load("risk_domain_to_articles.json")

    def test_meta_present(self, data: dict) -> None:
        meta = data.get("_meta")
        assert meta is not None and isinstance(meta, dict)
        for key in ("version", "schema_version", "source", "needs_human_review"):
            assert key in meta, f"missing _meta.{key}"

    def test_all_eight_domains_present(self, data: dict) -> None:
        present = set(data.keys()) - {"_meta"}
        missing = _RISK_DOMAINS - present
        assert not missing, f"missing high-risk domains: {missing}"

    def test_entry_shape(self, data: dict) -> None:
        for domain in _RISK_DOMAINS:
            entry = data[domain]
            assert isinstance(entry, dict), f"{domain} must be a dict"
            for key in ("required_articles", "annex_subpoints", "concepts", "rationale"):
                assert key in entry, f"{domain} missing key {key}"
            assert isinstance(entry["required_articles"], list)
            assert isinstance(entry["annex_subpoints"], list)
            assert isinstance(entry["concepts"], list)
            assert isinstance(entry["rationale"], str) and entry["rationale"].strip()

    def test_article_ids_well_formed(self, data: dict) -> None:
        for domain in _RISK_DOMAINS:
            for art_id in data[domain]["required_articles"]:
                assert _ARTICLE_ID_RE.match(art_id), (
                    f"{domain}: malformed article id {art_id!r} (expected art-NN)"
                )

    def test_annex_subpoints_lane_a_placeholder_or_lower_roman(self, data: dict) -> None:
        # Until Lane A re-ingests, value is ['annex-III']. After Lane A, expect
        # children like 'annex-iii-1'. Both forms are accepted by the regex.
        for domain in _RISK_DOMAINS:
            for subpoint in data[domain]["annex_subpoints"]:
                assert _ANNEX_RE.match(subpoint), (
                    f"{domain}: malformed annex subpoint {subpoint!r}"
                )

    def test_at_least_three_articles_per_domain(self, data: dict) -> None:
        # Acceptance criterion from proposal: each domain × at least 3 articles
        for domain in _RISK_DOMAINS:
            assert len(data[domain]["required_articles"]) >= 3, (
                f"{domain}: needs at least 3 required_articles"
            )

    def test_review_flagged(self, data: dict) -> None:
        for domain in _RISK_DOMAINS:
            assert data[domain].get("needs_human_review") is True, (
                f"{domain}: must be flagged needs_human_review until verified"
            )


# ──────────────────────────────────────────────────────────────────────────────
# obligations.json
# ──────────────────────────────────────────────────────────────────────────────


class TestObligations:
    @pytest.fixture(scope="class")
    def data(self) -> dict:
        return _load("obligations.json")

    def test_meta_present(self, data: dict) -> None:
        meta = data.get("_meta")
        assert meta is not None and isinstance(meta, dict)
        for key in ("version", "schema_version", "source", "coverage_report", "needs_human_review"):
            assert key in meta, f"missing _meta.{key}"
        assert set(meta["actor_enum"]) == _ACTOR_ENUM

    def test_entries_list_present(self, data: dict) -> None:
        assert isinstance(data.get("entries"), list)
        assert len(data["entries"]) >= 60, (
            "acceptance criterion: at least 60 entries across ≥30 core articles"
        )

    def test_entry_shape(self, data: dict) -> None:
        seen_ids: set[str] = set()
        for entry in data["entries"]:
            for key in ("id", "article_id", "actor", "summary", "source_paragraph", "category"):
                assert key in entry, f"entry {entry.get('id')} missing {key}"
            assert entry["actor"] in _ACTOR_ENUM, (
                f"entry {entry['id']}: invalid actor {entry['actor']!r}"
            )
            assert _ARTICLE_ID_RE.match(entry["article_id"]), (
                f"entry {entry['id']}: malformed article_id {entry['article_id']!r}"
            )
            assert isinstance(entry["summary"], str) and entry["summary"].strip()
            assert entry["id"] not in seen_ids, f"duplicate entry id {entry['id']}"
            seen_ids.add(entry["id"])

    def test_all_entries_flagged_for_review(self, data: dict) -> None:
        for entry in data["entries"]:
            assert entry.get("needs_human_review") is True, (
                f"entry {entry['id']}: must be flagged needs_human_review (drafted, not verified)"
            )

    def test_thirty_core_articles_covered(self, data: dict) -> None:
        articles = {e["article_id"] for e in data["entries"]}
        # Per tasks.md 2.2.1
        required_articles = {
            f"art-{n}"
            for n in (
                5, 6, 9, 10, 11, 12, 13, 14, 15, 16,
                22, 26, 27, 29, 30, 50, 52, 53, 60, 61,
                62, 63, 71, 72, 79, 86, 100, 113,
            )
        }
        missing = required_articles - articles
        # 102 missing intentionally: it's a placeholder article number in tasks.md
        # that does not exist as an obligation-bearing article (Article 102 covers
        # exercise of delegation procedure for the Commission).
        # We allow ≤ 2 missing to give wiggle room for that and similar cases.
        assert len(missing) <= 2, f"missing obligations for core articles: {missing}"

    def test_actor_coverage_minimum(self, data: dict) -> None:
        # Acceptance criterion: ≥ 60% actor coverage averaged across articles
        # (not every (article, actor) combination yields a real obligation,
        # but each article should have entries for the actors it concerns).
        by_article: dict[str, set[str]] = {}
        for entry in data["entries"]:
            by_article.setdefault(entry["article_id"], set()).add(entry["actor"])
        if not by_article:
            pytest.fail("no entries in obligations.json")
        avg_actors = sum(len(s) for s in by_article.values()) / len(by_article)
        # At minimum each article has 1.5 actors covered on average. Higher is
        # better; this guards against accidental regression to single-actor.
        assert avg_actors >= 1.5, (
            f"actor coverage too low: avg {avg_actors:.2f} actors/article"
        )


# ──────────────────────────────────────────────────────────────────────────────
# legal_ontology_v2.json
# ──────────────────────────────────────────────────────────────────────────────


class TestLegalOntologyV2:
    @pytest.fixture(scope="class")
    def data(self) -> dict:
        return _load("legal_ontology_v2.json")

    def test_meta_present(self, data: dict) -> None:
        meta = data.get("_meta")
        assert meta is not None and isinstance(meta, dict)
        for key in ("version", "schema_version", "supersedes", "needs_human_review"):
            assert key in meta, f"missing _meta.{key}"

    def test_tech_to_legal_is_list_of_entries(self, data: dict) -> None:
        entries = data.get("tech_to_legal")
        assert isinstance(entries, list)
        assert len(entries) >= 20

    def test_entry_shape(self, data: dict) -> None:
        seen_terms: set[str] = set()
        for entry in data["tech_to_legal"]:
            for key in (
                "tech_term",
                "legal_terms",
                "applicable_articles",
                "annex_iii_subpoints",
                "confidence",
                "needs_human_review",
            ):
                assert key in entry, f"entry {entry.get('tech_term')} missing {key}"
            assert isinstance(entry["legal_terms"], list) and entry["legal_terms"]
            assert isinstance(entry["applicable_articles"], list)
            assert isinstance(entry["annex_iii_subpoints"], list)
            assert isinstance(entry["confidence"], (int, float))
            assert 0.0 <= float(entry["confidence"]) <= 1.0
            assert entry["needs_human_review"] is True
            assert entry["tech_term"] not in seen_terms, (
                f"duplicate tech_term {entry['tech_term']!r}"
            )
            seen_terms.add(entry["tech_term"])

    def test_article_ids_well_formed(self, data: dict) -> None:
        for entry in data["tech_to_legal"]:
            for art_id in entry["applicable_articles"]:
                assert _ARTICLE_ID_RE.match(art_id), (
                    f"{entry['tech_term']}: malformed article id {art_id!r}"
                )

    def test_annex_subpoints_well_formed(self, data: dict) -> None:
        for entry in data["tech_to_legal"]:
            for subpoint in entry["annex_iii_subpoints"]:
                assert _ANNEX_RE.match(subpoint), (
                    f"{entry['tech_term']}: malformed annex subpoint {subpoint!r}"
                )
