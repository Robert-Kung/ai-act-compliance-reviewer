"""LLM quality evals for i18n report generation + translation.

These hit a live LLM (configured provider in settings) and are therefore SKIPPED
by default. Run them explicitly against a reachable provider:

    RUN_EVALS=1 python -m pytest tests/evals/test_i18n_evals.py -v -s

- 5.4: zh-vs-en synthesizer output on the same gap set — baseline parity +
  flag silent zh degradation (empty / non-CJK Chinese output).
- 5.5: translator output preserves severity/ids across all gaps and renders the
  legal glossary term consistently.

`-s` surfaces the generated text for human review (the qualitative half of an
eval; the asserts cover the mechanical invariants).
"""

import os
import re

import pytest

from app.models.report import ComplianceGap, GapReport, LegalReference, ReportSummary
from app.services.synthesizer import _generate_executive_summary
from app.services.translator import translate_report

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_EVALS"),
    reason="LLM eval — set RUN_EVALS=1 with a reachable provider to run.",
)

_CJK = re.compile(r"[一-鿿]")


def _gaps() -> list[ComplianceGap]:
    return [
        ComplianceGap(
            id="gap-01", severity="high", confidence_tier="confirmed", confidence=0.9,
            title="Missing high-risk transparency notice",
            description="The system is a high-risk AI system but provides no Article 50 disclosure.",
            suggestion="Add a clear AI-interaction notice and complete a conformity assessment.",
            tags=["transparency"],
        ),
        ComplianceGap(
            id="gap-02", severity="medium", confidence_tier="confirmed", confidence=0.8,
            title="No human oversight on automated decisions",
            description="High-risk automated decisions lack human oversight per Article 14.",
            suggestion="Introduce human oversight controls.",
            tags=["employment"],
        ),
    ]


@pytest.mark.asyncio
async def test_eval_5_4_zh_vs_en_synthesizer_parity():
    gaps = _gaps()
    en = await _generate_executive_summary(gaps, language="en")
    zh = await _generate_executive_summary(gaps, language="zh-Hant")

    print("\n--- EN exec summary ---\n", en)
    print("\n--- ZH exec summary ---\n", zh)

    # Neither locale silently degrades to empty.
    assert en.strip(), "EN executive summary is empty"
    assert zh.strip(), "ZH executive summary is empty (silent degradation)"
    # zh output is actually Traditional Chinese, not English fallback.
    assert _CJK.search(zh), "ZH summary contains no CJK characters — degraded to English"
    # Rough length parity (zh should not be a one-liner stub vs a full en paragraph).
    assert len(zh) > 0.3 * len(en), "ZH summary is suspiciously short vs EN"


@pytest.mark.asyncio
async def test_eval_5_5_translator_preserves_structure_and_terms():
    report = GapReport(
        job_id="eval", language="en",
        summary=ReportSummary(high_risk=2, total_gaps=2),
        gaps=_gaps(),
        executive_summary="Two high-risk gaps: transparency and human oversight.",
    )
    # add a reference to confirm references.text is untouched
    report.gaps[0].references = [LegalReference(node_id="art-50-1", text="Providers shall ensure...")]

    out = await translate_report(report, "zh-Hant")
    assert out.machine_translated, "translation failed (returned original)"

    # ids + severity preserved for every gap
    assert [g.id for g in out.gaps] == [g.id for g in report.gaps]
    assert [g.severity for g in out.gaps] == [g.severity for g in report.gaps]
    # references.text byte-for-byte unchanged
    assert out.gaps[0].references[0].text == "Providers shall ensure..."

    # glossary term used consistently: every gap that mentioned "high-risk" in
    # English renders 高風險 in Chinese.
    for orig, tr in zip(report.gaps, out.gaps):
        print(f"\n[{tr.id}] {tr.title}\n  {tr.description}")
        if "high-risk" in (orig.title + orig.description).lower():
            assert "高風險" in (tr.title + tr.description), f"{tr.id}: glossary term 高風險 missing"
