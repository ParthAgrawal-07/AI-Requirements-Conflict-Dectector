"""Ownership edge paths: a reassignment that changes nothing and unknown requirements or
requests (Bansil — US-36, FR-59, DR-11)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.intake import ownership
from app.models import AuditLog, Project, Requirement, User
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture
def ctx(db_session: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db_session, user, Scope(project.workspace_id, project.id))


def test_a_reassignment_to_the_same_group_changes_nothing(
    db_session: Session,
    ctx: AccessContext,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requirement = make_requirement(stakeholder_group="Security")
    published: list[Any] = []
    monkeypatch.setattr(ownership.deltas, "publish", lambda *a, **k: published.append(a))

    sentences = ownership.reassign(db_session, ctx, requirement.id, group=" Security ",
                                   set_group=True)  # fmt: skip

    assert sentences == [] and published == []
    assert (
        db_session.scalar(select(AuditLog.id).where(AuditLog.requirement_id == requirement.id))
        is None
    )


def test_unknown_requirements_and_requests_are_not_found(
    db_session: Session, ctx: AccessContext
) -> None:
    with pytest.raises(NotFoundError):
        ownership.reassign(db_session, ctx, uuid.uuid4(), set_group=True, group="x")
    with pytest.raises(NotFoundError):
        ownership.decide(db_session, ctx, uuid.uuid4(), accept=True)
