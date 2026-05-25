"""Unit tests for Annex sub-point parsing in the EU AI Act ingestion pipeline.

Verifies Lane A (rag-data-and-graph-alignment) requirements:
  - Annex III splits into 8 sub-points covering all high-risk domains
  - Annex IV sub-points also split (regression guard against over-fitting to Annex III)
  - chunk_id rule `annex-{roman_lower}-{N}` (D5)
  - parent_id wiring
"""

import re
from pathlib import Path

import pytest

from app.rag.ingestion import EUAIActIngestionPipeline

_SOURCE = Path(__file__).parent.parent.parent / "data" / "eu_ai_act" / "eu_ai_act_oj.xhtml"


@pytest.mark.skipif(not _SOURCE.exists(), reason="OJ XHTML not downloaded")
class TestAnnexSubpoints:
    @pytest.fixture(scope="class")
    def chunks(self):
        return EUAIActIngestionPipeline(_SOURCE).parse()

    @pytest.fixture(scope="class")
    def annex_iii_subpoints(self, chunks):
        return [
            c for c in chunks
            if c.metadata.level == "annex_subpoint"
            and c.metadata.parent_id == "annex-III"
        ]

    def test_annex_iii_splits_into_8_subpoints(self, annex_iii_subpoints):
        assert len(annex_iii_subpoints) == 8, (
            f"Annex III should yield 8 sub-points, got {len(annex_iii_subpoints)}: "
            f"{[s.metadata.chunk_id for s in annex_iii_subpoints]}"
        )

    def test_annex_iii_subpoint_chunk_ids(self, annex_iii_subpoints):
        ids = sorted(s.metadata.chunk_id for s in annex_iii_subpoints)
        expected = [f"annex-iii-{n}" for n in range(1, 9)]
        assert ids == sorted(expected)

    def test_annex_iii_subpoint_parent_id(self, annex_iii_subpoints):
        for sp in annex_iii_subpoints:
            assert sp.metadata.parent_id == "annex-III"
            assert sp.metadata.level == "annex_subpoint"

    @pytest.mark.parametrize(
        "domain_keyword",
        [
            "biometric",            # 1. Biometrics
            "critical",             # 2. Critical infrastructure
            "education",            # 3. Education and vocational training
            "employment",           # 4. Employment
            "essential",            # 5. Essential private/public services
            "law enforcement",      # 6. Law enforcement
            "migration",            # 7. Migration / asylum / border
            "justice",              # 8. Administration of justice and democratic processes
        ],
    )
    def test_annex_iii_covers_eight_high_risk_domains(
        self, annex_iii_subpoints, domain_keyword
    ):
        haystack = " ".join(
            (sp.metadata.title + " " + sp.text).lower() for sp in annex_iii_subpoints
        )
        assert domain_keyword in haystack, (
            f"Annex III sub-points missing keyword '{domain_keyword}'"
        )

    def test_annex_iii_subpoint_titles_nonempty(self, annex_iii_subpoints):
        for sp in annex_iii_subpoints:
            assert sp.metadata.title.strip(), f"Empty title for {sp.metadata.chunk_id}"

    def test_annex_iii_subpoint_text_substantial(self, annex_iii_subpoints):
        for sp in annex_iii_subpoints:
            assert len(sp.text) >= 40, (
                f"Sub-point {sp.metadata.chunk_id} text too short: {sp.text!r}"
            )

    def test_annex_iv_subpoints_also_split(self, chunks):
        """Regression: regex should split Annex IV's numbered items too, not just III."""
        annex_iv_subs = [
            c for c in chunks
            if c.metadata.level == "annex_subpoint"
            and c.metadata.parent_id == "annex-IV"
        ]
        assert len(annex_iv_subs) >= 5, (
            f"Annex IV should split into multiple sub-points (technical documentation "
            f"items 1-9), got {len(annex_iv_subs)}"
        )
        for sp in annex_iv_subs:
            assert re.fullmatch(r"annex-iv-\d+", sp.metadata.chunk_id)

    def test_parent_annex_chunk_still_present(self, chunks):
        """Sub-points are emitted IN ADDITION to the chapter-level annex chunk."""
        parent = next(
            (c for c in chunks if c.metadata.chunk_id == "annex-III"), None
        )
        assert parent is not None
        assert parent.metadata.level == "annex"
