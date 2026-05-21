"""Report Synthesizer Agent — executive summary + domain-sorted gap report."""

import json
import re
from datetime import datetime

from app.models.report import ComplianceGap, GapReport, ReportSummary
from app.services import get_default_model, get_llm_client
from app.services.retry import call_with_retry

SYNTHESIZER_SYSTEM_PROMPT = """You are an EU AI Act Compliance Report Writer producing an executive summary.

STRICT RULES:
1. Do NOT add any new compliance findings or legal citations.
2. Your ONLY role is to synthesize and communicate the existing findings provided.
3. De-duplicate identical technical recommendations — mention each remediation once.
4. Write ≤300 words. Target audience: senior management and legal counsel.
5. Structure: opening sentence (system overview), main risk areas, top 3 actionable priorities.

Return ONLY a JSON object: {"executive_summary": "..."}"""


# Annex III domains for sort ordering (before general_purpose)
_ANNEX_III_DOMAINS = {
    "biometrics", "critical_infrastructure", "education", "employment",
    "essential_services", "law_enforcement", "migration_border", "justice_democracy",
}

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


async def _generate_executive_summary(gaps: list[ComplianceGap]) -> str:
    """Single LLM call to generate ≤300-word executive summary from existing gaps."""
    if not gaps:
        return "No compliance gaps were identified. The system appears to meet EU AI Act requirements based on the analyzed documentation."

    client = get_llm_client()
    model = get_default_model()

    # Prepare compact gap list (no new info, just what's already in gaps)
    gap_lines = []
    seen_suggestions: set[str] = set()
    for g in gaps[:20]:  # Cap at 20 gaps to stay within context
        sugg_key = g.suggestion[:80].lower()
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
            {"role": "system", "content": SYNTHESIZER_SYSTEM_PROMPT},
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
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", content)
    if match:
        content = match.group(1).strip()

    try:
        parsed = json.loads(content)
        return parsed.get("executive_summary", "")
    except json.JSONDecodeError:
        return content[:300]


async def run_synthesizer(
    job_id: str,
    gaps: list[ComplianceGap],
    system_features: list[dict] | None = None,
) -> GapReport:
    """Generate final structured compliance report with executive summary."""

    # Separate emergent risks for dedicated section
    emergent = [g for g in gaps if g.emergent_risk]
    standard = [g for g in gaps if not g.emergent_risk]

    # Sort standard gaps
    sorted_gaps = _sort_gaps(standard)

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
        [g for g in gaps if g.confidence_tier in ("confirmed", "potential")]
    )

    return GapReport(
        job_id=job_id,
        summary=summary,
        gaps=sorted_gaps,
        emergent_risks=emergent,
        domain_breakdown=domain_breakdown,
        system_features=system_features or [],
        executive_summary=executive_summary,
        disclaimer="This report is for informational purposes only and does not constitute legal advice.",
        generated_at=datetime.utcnow().isoformat(),
    )
