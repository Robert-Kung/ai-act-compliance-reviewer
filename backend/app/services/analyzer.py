"""System Analyzer Agent — extracts AI system features from architecture documents."""

import json
import re

from app.services import get_default_model, get_llm_client
from app.services.orchestrator import SystemFeature

SYSTEM_PROMPT = """You are a System Analyzer Agent specializing in AI systems architecture.
Your task is to analyze a system architecture document and extract all AI-related components,
their risk indicators, and relevant technical details.

Output a JSON array of features, each with:
- name: component/feature name
- category: one of "llm", "biometric", "decision_system", "data_processing", "asr", "recommendation", "generation", "classification", "other"
- risk_indicators: list of risk factors (e.g., "no human oversight", "processes personal data", "automated decision")
- description: brief description of what this component does

Only include components that are relevant to AI Act compliance assessment."""


async def run_analyzer(document_text: str) -> list[SystemFeature]:
    """
    Analyze a system architecture document and extract AI system features.

    Args:
        document_text: The full text of the uploaded architecture document.

    Returns:
        List of extracted SystemFeature objects.
    """
    client = get_llm_client()
    model = get_default_model()

    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Analyze the following system architecture document and extract all AI-related features. Return ONLY a JSON array (no markdown, no explanation):\n\n{document_text[:15000]}",
            },
        ],
        temperature=0.1,
    )

    # Parse JSON response (handle markdown code fences if present)
    content = response.choices[0].message.content or "[]"
    # Strip ```json ... ``` fences if present
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", content)
    if match:
        content = match.group(1).strip()
    try:
        parsed = json.loads(content)
        features = parsed if isinstance(parsed, list) else parsed.get("features", [])
    except json.JSONDecodeError:
        features = []

    return [SystemFeature(**f) for f in features]
