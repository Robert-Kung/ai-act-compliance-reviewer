"""(De)serialization between in-memory job objects and JSONB columns.

`model_dump(mode="json")` / `to_jsonable_python` are used because enums and
tz-aware datetimes are not JSON-native under a plain `model_dump`. The
`state` blob excludes `document_text` (the ≤10 MB input) so per-step
`merge_state` writes stay small (design D2).
"""

from __future__ import annotations

from typing import Any, Optional

import structlog
from pydantic_core import to_jsonable_python

from app.models.agent import AgentMessage
from app.models.report import GapReport

_log = structlog.get_logger()

# Stripped from the persisted `state` blob:
# - document_text: reconstructed from its own column on read (avoids the ≤10MB
#   per-step rewrite).
# - messages: the authoritative copy lives in the `messages` column (appended by
#   add_message); the per-node state delta only ever carries the last node's
#   message slice, so persisting it here would be a misleading partial.
_STATE_EXCLUDED_KEYS = ("document_text", "messages")


def report_to_jsonb(report: Optional[GapReport]) -> Optional[dict[str, Any]]:
    return report.model_dump(mode="json") if report is not None else None


def messages_to_jsonb(messages: list[AgentMessage]) -> list[dict[str, Any]]:
    return [m.model_dump(mode="json") for m in messages]


def state_to_jsonb(state: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Serialize ComplianceState to JSON-native form, minus excluded keys."""
    if state is None:
        return None
    trimmed = {k: v for k, v in state.items() if k not in _STATE_EXCLUDED_KEYS}
    return to_jsonable_python(trimmed)


def extract_document_text(state: Optional[dict[str, Any]]) -> Optional[str]:
    """Pull `document_text` out of a state dict for storage in its own column."""
    if state is None:
        return None
    value = state.get("document_text")
    return value if isinstance(value, str) and value else None


def report_from_jsonb(raw: Optional[dict[str, Any]], job_id: str) -> tuple[Optional[GapReport], bool]:
    """Return (report, unreadable). On validation failure, never substitute an
    empty report — flag it unreadable and preserve the raw data (D7)."""
    if raw is None:
        return None, False
    try:
        return GapReport.model_validate(raw), False
    except Exception as exc:  # noqa: BLE001 — surface any deserialization failure
        _log.error("report_deserialize_failed", job_id=job_id, error=str(exc))
        return None, True


def messages_from_jsonb(raw: Optional[list[dict[str, Any]]]) -> list[AgentMessage]:
    if not raw:
        return []
    out: list[AgentMessage] = []
    for item in raw:
        try:
            out.append(AgentMessage.model_validate(item))
        except Exception as exc:  # noqa: BLE001
            _log.warning("message_deserialize_skipped", error=str(exc))
    return out


def state_from_jsonb(
    raw: Optional[dict[str, Any]], document_text: Optional[str]
) -> Optional[dict[str, Any]]:
    """Rebuild the state dict, re-injecting document_text from its column."""
    if raw is None:
        return None
    state = dict(raw)
    if document_text is not None:
        state["document_text"] = document_text
    return state
