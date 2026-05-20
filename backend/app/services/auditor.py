"""Compliance Auditor Agent — performs gap analysis between system features and legal requirements."""

import json
import re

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
        f"- {f.get('name','?')} ({f.get('category','?')}): {f.get('description','')}. Risks: {', '.join(f.get('risk_indicators', []))}"
        for f in system_features
    )

    _MAX_CHUNK_CHARS = 400
    _MAX_LEGAL_CHARS = 8_000
    legal_text_full = "\n\n".join(
        f"[{c['node_id']}] {c['article']}:\n{c['text'][:_MAX_CHUNK_CHARS]}" for c in legal_chunks
    )
    legal_text = legal_text_full[:_MAX_LEGAL_CHARS]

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
        refs = []
        for r in g.get("references", []):
            if isinstance(r, dict):
                try:
                    refs.append(LegalReference(**r))
                except Exception:
                    pass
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
