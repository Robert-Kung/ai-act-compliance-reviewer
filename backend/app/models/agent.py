"""Pydantic models for agent status and messages."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[dict] = None
