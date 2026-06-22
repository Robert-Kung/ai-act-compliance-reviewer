"""SQLAlchemy ORM models for persisted jobs.

A single `jobs` table holds scalar metadata as typed columns and the rich
structures (`report`, `messages`, `state`) as JSONB. `document_text` (the
uploaded input, up to 10 MB) is stored once in its own column and is excluded
from the per-step `state` blob so `merge_state` does not rewrite it on every
node (see design D2).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, String, Text, false, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class JobRow(Base):
    """Durable row for a compliance analysis job."""

    __tablename__ = "jobs"

    job_id: Mapped[str] = mapped_column(String, primary_key=True)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Uploaded document text, stored once. Excluded from `state` JSONB.
    document_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Rich structures (JSONB).
    report: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    messages: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    state: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    # Set when a stored `report` fails to deserialize on read (schema drift, D7).
    # The raw report JSONB is preserved; this flags it as unreadable rather than
    # silently substituting an empty report.
    report_unreadable: Mapped[bool] = mapped_column(
        default=False, nullable=False, server_default=false()
    )
