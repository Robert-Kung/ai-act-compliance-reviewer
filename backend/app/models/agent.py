"""Pydantic models for agent status and messages."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    """Timezone-aware UTC now (replaces deprecated datetime.utcnow())."""
    return datetime.now(timezone.utc)


class AgentName(str, Enum):
    ROUTER = "Router"
    SYSTEM_ANALYZER = "System_Analyzer"
    LEGAL_RETRIEVER = "Legal_Retriever"
    COMPLIANCE_AUDITOR = "Compliance_Auditor"
    REPORT_SYNTHESIZER = "Report_Synthesizer"


class AgentStatus(str, Enum):
    PENDING = "PENDING"
    WORKING = "WORKING"
    DONE = "DONE"
    ERROR = "ERROR"


class AgentMessage(BaseModel):
    """Real-time message from an agent during execution."""

    agent: AgentName
    status: AgentStatus
    message: str
    timestamp: datetime = Field(default_factory=_utcnow)
    duration_ms: Optional[int] = None  # Wall-clock elapsed time for this agent
    tokens_used: Optional[int] = None  # Total LLM tokens consumed by this agent
    detail: Optional[str] = None  # Error detail text when status == ERROR
    metadata: Optional[dict] = None
