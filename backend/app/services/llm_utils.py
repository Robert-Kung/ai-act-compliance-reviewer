"""Shared LLM output utilities."""

import json
import re
from typing import Any

# Locale codes the system supports, mapped to a human-readable name the model
# understands. "en" is the model's default output language.
LANGUAGE_NAMES = {"en": "English", "zh-Hant": "Traditional Chinese (繁體中文)"}


def language_directive(language: str) -> str:
    """Return a system-prompt suffix forcing human-readable output into `language`.

    English returns an empty string (the model's default — keeps en prompts
    byte-for-byte unchanged for back-compat). For other locales, instruct the
    model to write only the human-readable fields in the target language while
    leaving JSON keys, ids, severity enum values, tags, and legal node_ids in
    English, and to leave quoted legal excerpts untranslated.
    """
    if language == "en":
        return ""
    name = LANGUAGE_NAMES.get(language, "English")
    return (
        f"\n\nIMPORTANT — OUTPUT LANGUAGE: Write ALL human-readable text "
        f"(titles, descriptions, suggestions, summaries) in {name}. "
        f"Keep every JSON key, id, severity value (high/medium/low), tag, and "
        f"legal node_id (e.g. art-50-1) exactly as specified — do not translate "
        f"those. Do not translate quoted legal excerpts."
    )


def _parse_llm_json(content: str) -> Any | None:
    """Strip markdown fences and parse JSON. Returns None on failure."""
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", content)
    if match:
        content = match.group(1).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None
