"""Compliance Auditor Agent — performs gap analysis between system features and legal requirements."""

from app.models.report import ComplianceGap, LegalReference
from app.services import get_default_model, get_llm_client
from app.services.orchestrator import LegalChunk, SystemFeature

SYSTEM_PROMPT = """You are a Compliance Auditor Agent specializing in the EU AI Act (Regulation 2024/1689).
Your task is to perform a gap analysis: compare the system's AI features against retrieved legal requirements
and identify any compliance gaps.

For each gap found, provide:
- id: unique gap identifier (e.g., "gap-01")
- severity: "high" | "medium" | "low"
- title: concise title of the compliance issue
- description: detailed explanation of the gap
- suggestion: actionable recommendation to address the gap
- tags: relevant categorization tags
- confidence: your confidence score (0.0-1.0) in this assessment
- references: list of {node_id, text} pairs citing the relevant legal text

Output as a JSON object with a "gaps" array.
If you need more legal context to make a determination, add a gap with id "needs_more_context"."""


async def run_auditor(
    system_features: list[SystemFeature],
    legal_chunks: list[LegalChunk],
) -> list[ComplianceGap]:
    """
    Perform compliance gap analysis.

    Args:
        system_features: AI features extracted from the system architecture.
        legal_chunks: Relevant legal text chunks from the retriever.

    Returns:
        List of identified compliance gaps.
    """
    client = get_llm_client()
    model = get_default_model()

    # Format context for the LLM
    features_text = "\n".join(
        f"- {f['name']} ({f['category']}): {f['description']}. Risks: {', '.join(f['risk_indicators'])}"
        for f in system_features
    )

    legal_text = "\n\n".join(
        f"[{c['node_id']}] {c['article']}:\n{c['text']}" for c in legal_chunks
    )

    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"""## System Features Under Review:
{features_text}

## Relevant EU AI Act Legal Text:
{legal_text}

Perform a gap analysis. Return ONLY a JSON object with a \"gaps\" array (no markdown, no explanation).""",
            },
        ],
        temperature=0.2,
    )

    import json, re

    content = response.choices[0].message.content or "{}"
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", content)
    if match:
        content = match.group(1).strip()
    try:
        parsed = json.loads(content)
        gaps_raw = parsed.get("gaps", [])
    except json.JSONDecodeError:
        gaps_raw = []

    gaps = []
    for g in gaps_raw:
        refs = [LegalReference(**r) for r in g.get("references", [])]
        gaps.append(
            ComplianceGap(
                id=g.get("id", f"gap-{len(gaps)+1:02d}"),
                severity=g.get("severity", "medium"),
                title=g.get("title", ""),
                description=g.get("description", ""),
                suggestion=g.get("suggestion", ""),
                tags=g.get("tags", []),
                confidence=g.get("confidence", 0.5),
                references=refs,
            )
        )

    return gaps
