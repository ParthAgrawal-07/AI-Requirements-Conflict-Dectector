"""LLMUsage model — one row per AI call, for the usage counter and its log (NFR-28, US-31).

Token counts are *estimates* (about four characters per token) because the transports return
text only; the call count is exact. ``status`` is ``ok``, ``failed`` (the provider errored) or
``blocked`` (refused because the month's allowance was used up; it never reached the provider
and does not count as a used call).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class LLMUsage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "llm_usage_log"
    __table_args__ = (Index("ix_llm_usage_log_project_id_at", "project_id", "at"),)

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    model: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(16), default="ok")
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
