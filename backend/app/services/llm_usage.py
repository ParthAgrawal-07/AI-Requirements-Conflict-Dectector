"""AI usage: record every call and summarise a project's month (NFR-28, US-31).

The allowance is ``projects.llm_budget_monthly_calls`` (a manager can raise it). "Used" is the
number of calls that reached the provider this calendar month (UTC), counted from the log so it
stays right even if the Redis counter is unreachable. Tokens are estimates (see the model).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LLMUsage, Project

logger = logging.getLogger(__name__)

LOW_WATER = 0.8  # the UI warns from 80% used


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4) if text else 0


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month_start(now: datetime | None = None) -> datetime:
    start = month_start(now)
    return (
        start.replace(year=start.year + 1, month=1)
        if start.month == 12
        else start.replace(month=start.month + 1)
    )


def record(
    project_id: uuid.UUID | None, model: str, status: str, input_tokens: int, output_tokens: int
) -> None:
    """Write one usage row in its own transaction. Never raises: counting must not fail a call."""
    try:
        from app.core.database import session_scope

        with session_scope() as db:
            db.add(
                LLMUsage(
                    project_id=project_id,
                    model=model[:120],
                    status=status,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            )
    except Exception:  # noqa: BLE001 — a logging blip must not break an analysis
        logger.warning("Could not record LLM usage for %s", project_id, exc_info=True)


@dataclass(frozen=True)
class Usage:
    limit: int
    used: int
    blocked: int
    input_tokens: int
    output_tokens: int
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit

    @property
    def low(self) -> bool:
        return not self.exhausted and self.limit > 0 and self.used >= self.limit * LOW_WATER


def project_usage(db: Session, project: Project, now: datetime | None = None) -> Usage:
    row = db.execute(
        select(
            func.count().filter(LLMUsage.status != "blocked"),
            func.count().filter(LLMUsage.status == "blocked"),
            func.coalesce(func.sum(LLMUsage.input_tokens), 0),
            func.coalesce(func.sum(LLMUsage.output_tokens), 0),
        ).where(LLMUsage.project_id == project.id, LLMUsage.at >= month_start(now))
    ).one()
    return Usage(
        limit=project.llm_budget_monthly_calls,
        used=int(row[0]),
        blocked=int(row[1]),
        input_tokens=int(row[2]),
        output_tokens=int(row[3]),
        resets_at=next_month_start(now),
    )


def recent_calls(db: Session, project_id: uuid.UUID, limit: int = 50) -> list[LLMUsage]:
    return list(
        db.scalars(
            select(LLMUsage)
            .where(LLMUsage.project_id == project_id)
            .order_by(LLMUsage.at.desc())
            .limit(limit)
        )
    )


def workspace_projects(db: Session, workspace_id: uuid.UUID) -> list[Project]:
    return list(
        db.scalars(
            select(Project).where(Project.workspace_id == workspace_id).order_by(Project.name)
        )
    )
