"""AI usage routes (NFR-28, US-31): how many AI calls a project has left this month, with a log.

``GET /projects/{id}/llm-usage`` (``view``) — used, left, limit, estimated tokens and when it
resets; ``exhausted`` tells the UI to say the allowance is finished.
``GET /projects/{id}/llm-usage/log`` (``baseline.manage``) — the most recent calls.
``GET /workspaces/{id}/llm-usage`` (``view``) — the same totals for every project in the workspace.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import DbSession, requires
from app.core.errors import NotFoundError
from app.models import Project
from app.schemas.common import ErrorResponse
from app.services import llm_usage as usage_service
from app.services.access import AccessContext

router = APIRouter(tags=["ai-usage"])


class LLMUsageRead(BaseModel):
    project_id: uuid.UUID
    project_name: str
    limit: int
    used: int
    remaining: int
    blocked: int
    input_tokens: int
    output_tokens: int
    exhausted: bool
    low: bool
    resets_at: datetime


class WorkspaceUsageRead(BaseModel):
    limit: int
    used: int
    remaining: int
    input_tokens: int
    output_tokens: int
    exhausted: bool
    projects: list[LLMUsageRead]


class LLMCallRead(BaseModel):
    id: uuid.UUID
    at: datetime
    model: str
    status: str
    input_tokens: int
    output_tokens: int


def _read(project: Project, usage: usage_service.Usage) -> LLMUsageRead:
    return LLMUsageRead(
        project_id=project.id,
        project_name=project.name,
        limit=usage.limit,
        used=usage.used,
        remaining=usage.remaining,
        blocked=usage.blocked,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        exhausted=usage.exhausted,
        low=usage.low,
        resets_at=usage.resets_at,
    )


def _project(db: DbSession, ctx: AccessContext, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.workspace_id != ctx.workspace_id:
        raise NotFoundError("Project not found")
    return project


@router.get(
    "/projects/{project_id}/llm-usage",
    response_model=LLMUsageRead,
    summary="AI calls used and left this month for a project",
    responses={404: {"model": ErrorResponse, "description": "Not a member, or no such project"}},
)
def project_usage(
    project_id: uuid.UUID, ctx: Annotated[AccessContext, requires("view")], db: DbSession
) -> LLMUsageRead:
    project = _project(db, ctx, project_id)
    return _read(project, usage_service.project_usage(db, project))


@router.get(
    "/projects/{project_id}/llm-usage/log",
    response_model=list[LLMCallRead],
    summary="The latest AI calls for a project (managers)",
    responses={404: {"model": ErrorResponse, "description": "Not a member, or no such project"}},
)
def project_log(
    project_id: uuid.UUID,
    ctx: Annotated[AccessContext, requires("baseline.manage")],
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[LLMCallRead]:
    project = _project(db, ctx, project_id)
    return [
        LLMCallRead(
            id=row.id,
            at=row.at,
            model=row.model,
            status=row.status,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
        )
        for row in usage_service.recent_calls(db, project.id, limit)
    ]


@router.get(
    "/workspaces/{workspace_id}/llm-usage",
    response_model=WorkspaceUsageRead,
    summary="AI usage across the workspace's projects this month",
    responses={404: {"model": ErrorResponse, "description": "Not a member"}},
)
def workspace_usage(
    workspace_id: uuid.UUID, ctx: Annotated[AccessContext, requires("view")], db: DbSession
) -> WorkspaceUsageRead:
    rows = [
        _read(project, usage_service.project_usage(db, project))
        for project in usage_service.workspace_projects(db, ctx.workspace_id)
    ]
    limit = sum(r.limit for r in rows)
    used = sum(r.used for r in rows)
    return WorkspaceUsageRead(
        limit=limit,
        used=used,
        remaining=max(0, limit - used),
        input_tokens=sum(r.input_tokens for r in rows),
        output_tokens=sum(r.output_tokens for r in rows),
        exhausted=bool(rows) and all(r.exhausted for r in rows),
        projects=rows,
    )
