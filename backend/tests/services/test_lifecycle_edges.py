"""Lifecycle edge paths: a vanished requirement, a move to the current state and the sign-off
guards (Parth — US-37, FR-21, FR-61, FR-98, DR-13)."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models import AuditAction, AuditLog, Project, Requirement, RequirementState, User
from app.services import lifecycle
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture
def ctx(db_session: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db_session, user, Scope(project.workspace_id, project.id))


def code_of(call: Callable[[], object]) -> str | None:
    with pytest.raises(ConflictError) as error:
        call()
    return error.value.code


def test_moves_of_a_missing_or_unchanged_requirement_are_refused(
    db_session: Session, ctx: AccessContext, make_requirement: Callable[..., Requirement]
) -> None:
    gone = uuid.uuid4()
    assert (
        code_of(
            lambda: lifecycle.transition(
                db_session, ctx, gone, RequirementState.APPROVED, version=1
            )
        )
        == "gone"
    )
    requirement = make_requirement(state=RequirementState.PROPOSED)
    assert (
        code_of(
            lambda: lifecycle.transition(
                db_session, ctx, requirement.id, RequirementState.PROPOSED, version=1
            )
        )
        == "no_change"
    )


def test_sign_off_guards(
    db_session: Session, ctx: AccessContext, make_requirement: Callable[..., Requirement]
) -> None:
    assert code_of(lambda: lifecycle.sign_off(db_session, ctx, uuid.uuid4(), version=1)) == "gone"
    plain = make_requirement()
    assert code_of(lambda: lifecycle.sign_off(db_session, ctx, plain.id, version=1)) == (
        "not_protected"
    )
    protected = make_requirement(is_protected=True)
    assert code_of(lambda: lifecycle.sign_off(db_session, ctx, protected.id, version=2)) == (
        "version_changed"
    )


def test_signing_off_the_same_version_twice_is_audited_once(
    db_session: Session, ctx: AccessContext, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement(is_protected=True)
    lifecycle.sign_off(db_session, ctx, requirement.id, version=1)
    again = lifecycle.sign_off(db_session, ctx, requirement.id, version=1)

    assert again.signed_off_version == 1
    count = db_session.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action == AuditAction.SIGNED_OFF, AuditLog.requirement_id == requirement.id)
    )
    assert count == 1
