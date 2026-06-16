"""Report Synthesizer Agent — executive summary + domain-sorted gap report."""

import json
from datetime import datetime, timezone
from pathlib import Path

import structlog

from app.constants import MAX_GAPS_IN_REPORT, MAX_SUGGESTION_CHARS, _ANNEX_III_DOMAINS
from app.models.report import ComplianceGap, GapReport, ReportSummary
from app.services import get_default_model, get_llm_client
from app.services.llm_utils import _parse_llm_json, language_directive
from app.services.retry import call_with_retry

_log = structlog.get_logger()

_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "synthesizer.md"

_SYNTHESIZER_HARDCODED = (
    "PROMPT FILE MISSING: synthesizer.md failed to load. "
    'Synthesize compliance gaps into an executive summary. Return ONLY {"executive_summary": "..."}'
)


def _load_synthesizer_prompt() -> str:
    try:
        text = _PROMPT_PATH.read_text(encoding="utf-8")
        _log.info("prompt_loaded", path=str(_PROMPT_PATH), agent="synthesizer")
        return text
    except Exception:
        _log.warning("prompt_fallback", agent="synthesizer")
        return _SYNTHESIZER_HARDCODED


SYNTHESIZER_SYSTEM_PROMPT = _load_synthesizer_prompt()


# Confidence tier sort order
_TIER_ORDER = {"confirmed": 0, "potential": 1}


def _sort_gaps(gaps: list[ComplianceGap]) -> list[ComplianceGap]:
    """Sort gaps: Annex III domains first, then by confidence tier."""
    def key(g: ComplianceGap) -> tuple:
        # Extract domain from tags (best effort) — gap tags often include risk_domain
        domain_priority = 0 if any(
            t in _ANNEX_III_DOMAINS for t in g.tags
        ) else 1
        tier_priority = _TIER_ORDER.get(g.confidence_tier, 2)
        return (domain_priority, tier_priority, g.id)

    return sorted(gaps, key=key)


def _compute_domain_breakdown(gaps: list[ComplianceGap]) -> dict[str, int]:
    """Count gaps per risk domain (extracted from tags)."""
    breakdown: dict[str, int] = {}
    for gap in gaps:
        domain = "general_purpose"
        for tag in gap.tags:
            if tag in _ANNEX_III_DOMAINS or tag == "general_purpose":
                domain = tag
                break
        breakdown[domain] = breakdown.get(domain, 0) + 1
    return breakdown


async def _generate_executive_summary(gaps: list[ComplianceGap], language: str = "en") -> str:
    """Single LLM call to generate ≤300-word executive summary from existing gaps."""
    if not gaps:
        if language == "zh-Hant":
            return "未發現合規缺口。根據所分析的文件，本系統看來符合歐盟 AI 法案的要求。"
        return "No compliance gaps were identified. The system appears to meet EU AI Act requirements based on the analyzed documentation."

    client = get_llm_client()
    model = get_default_model()

    # Prepare compact gap list (no new info, just what's already in gaps)
    gap_lines = []
    seen_suggestions: set[str] = set()
    for g in gaps[:MAX_GAPS_IN_REPORT]:
        sugg_key = g.suggestion[:MAX_SUGGESTION_CHARS].lower()
        dedup_note = " [de-duplicated]" if sugg_key in seen_suggestions else ""
        seen_suggestions.add(sugg_key)
        gap_lines.append(
            f"- [{g.confidence_tier.upper()}] {g.title} ({g.severity} severity)"
            f"{dedup_note}: {g.description[:200]}"
        )

    gap_summary = "\n".join(gap_lines)

    response = await call_with_retry(
        client.chat.completions.create,
        model=model,
        messages=[
            {"role": "system", "content": SYNTHESIZER_SYSTEM_PROMPT + language_directive(language)},
            {
                "role": "user",
                "content": (
                    f"<Existing_Gaps>\n{gap_summary}\n</Existing_Gaps>\n\n"
                    "Write the executive summary. Return ONLY JSON: {\"executive_summary\": \"...\"}"
                ),
            },
        ],
        temperature=0.3,
    )

    content = response.choices[0].message.content or "{}"
    parsed = _parse_llm_json(content)
    if parsed is None:
        return content[:300]
    return parsed.get("executive_summary", "")


async def run_synthesizer(
    job_id: str,
    gaps: list[ComplianceGap],
    system_features: list[dict] | None = None,
    language: str = "en",
) -> GapReport:
    """Generate final structured compliance report with executive summary."""

    # Separate emergent risks for dedicated section
    emergent = [g for g in gaps if g.emergent_risk]
    standard = [g for g in gaps if not g.emergent_risk]

    # Sort standard gaps
    sorted_gaps = _sort_gaps(standard)

    # Renumber gap ids to be globally unique. The auditor assigns ids that are
    # only unique within a single feature's micro-audit (gap-01, gap-02…), so a
    # multi-feature report has many colliding ids — breaking React list keys on
    # the frontend and any id-keyed logic. Reassign sequentially over the final
    # display order; keep emergent risks in a separate id namespace.
    sorted_gaps = [g.model_copy(update={"id": f"gap-{i:03d}"}) for i, g in enumerate(sorted_gaps, 1)]
    emergent = [g.model_copy(update={"id": f"emergent-{i:03d}"}) for i, g in enumerate(emergent, 1)]

    # Summary statistics
    high = sum(1 for g in gaps if g.severity == "high")
    medium = sum(1 for g in gaps if g.severity == "medium")
    low = sum(1 for g in gaps if g.severity == "low")

    summary = ReportSummary(
        high_risk=high,
        medium_risk=medium,
        low_risk=low,
        total_gaps=len(gaps),
    )

    # Domain breakdown
    domain_breakdown = _compute_domain_breakdown(gaps)

    # Executive summary (single LLM call)
    executive_summary = await _generate_executive_summary(
        [g for g in gaps if g.confidence_tier in ("confirmed", "potential")],
        language=language,
    )

    disclaimer = (
        "本報告僅供參考，不構成法律意見。"
        if language == "zh-Hant"
        else "This report is for informational purposes only and does not constitute legal advice."
    )

    return GapReport(
        job_id=job_id,
        summary=summary,
        gaps=sorted_gaps,
        emergent_risks=emergent,
        domain_breakdown=domain_breakdown,
        system_features=system_features or [],
        executive_summary=executive_summary,
        disclaimer=disclaimer,
        generated_at=datetime.now(timezone.utc).isoformat(),
        language="zh-Hant" if language == "zh-Hant" else "en",
    )
