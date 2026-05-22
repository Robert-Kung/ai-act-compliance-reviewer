"""Shared LLM output utilities."""

import json
import re
from typing import Any


def _parse_llm_json(content: str) -> Any | None:
    """Strip markdown fences and parse JSON. Returns None on failure."""
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", content)
    if match:
        content = match.group(1).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None
