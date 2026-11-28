"""Roles and membership edge paths (Parth — US-27, US-49, FR-49, FR-79, SX-06): partial role
updates, taken names, privileged roles behind an active code, join races and no-op changes."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError
from app.core.permissions import DefaultRole
from app.models import Project, Role, User, Workspace
from app.services import join_codes, roles
from app.services import membership as membership_service
from app.services.access import AccessContext, Scope, build_access_context
from app.services.membership import get_default_role

ALL = frozenset({"view", "req.propose", "workspace.manage", "roles.manage"})


@pytest.fixture
def owner(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.OWNER)


def _ctx(db: Session, user: User, workspace: Workspace) -> AccessContext:
    return build_access_context(db, user, Scope(workspace.id, None))


def _custom(db: Session, workspace: Workspace, owner: User, name: str = "Reader") -> Role:
    return roles.create_role(
        db,
        workspace_id=workspace.id,
        actor=owner,
        actor_permissions=ALL,
        name=name,
        description="Reads",
        permissions={"view"},
    )


def test_a_default_role_cannot_be_updated(db_session: Session, owner: User) -> None:
    default = get_default_role(db_session, DefaultRole.DEVELOPER)

    with pytest.raises(ForbiddenError, match="Default roles"):
        roles.update_role(db_session, role=default, actor=owner, actor_permissions=ALL, name="x")


def test_name_and_description_change_alone(
    db_session: Session, workspace: Workspace, owner: User
) -> None:
    role = _custom(db_session, workspace, owner)

    updated = roles.update_role(
        db_session,
        role=role,
        actor=owner,
        actor_permissions=ALL,
        name="  Auditor ",
        description="",
    )

    assert (updated.name, updated.description) == ("Auditor", None)
    assert updated.permission_names == {"view"}


def test_renaming_to_a_taken_name_is_a_conflict(
    db_session: Session, workspace: Workspace, owner: User
) -> None:
    _custom(db_session, workspace, owner, "Reader")
    other = _custom(db_session, workspace, owner, "Writer")

    with pytest.raises(ConflictError, match="already has a role"):
        roles.update_role(db_session, role=other, actor=owner, actor_permissions=ALL, name="Reader")


def test_a_role_an_active_code_grants_cannot_gain_workspace_management(
    db_session: Session, workspace: Workspace, owner: User
) -> None:
    role = _custom(db_session, workspace, owner)
    join_codes.create_code(
        db_session, workspace_id=workspace.id, creator=owner, role_id=role.id, expires_in_days=7
    )

    with pytest.raises(ConflictError) as raised:
        roles.update_role(
            db_session,
            role=role,
            actor=owner,
            actor_permissions=ALL,
            permissions={"view", "roles.manage"},
        )

    assert raised.value.code == "role_granted_by_code"


def test_losing_the_race_to_join_is_a_conflict(
    db_session: Session,
    workspace: Workspace,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    member = make_user()
    # The pre-check saw no membership; the unique index catches the concurrent one.
    monkeypatch.setattr(membership_service, "active_membership", lambda *args: None)

    with pytest.raises(ConflictError, match="already a member"):
        membership_service.add_member(
            db_session,
            workspace_id=workspace.id,
            user_id=member.id,
            role_id=get_default_role(db_session, DefaultRole.DEVELOPER).id,
        )


def test_giving_someone_their_current_role_changes_nothing(
    db_session: Session, workspace: Workspace, owner: User, make_user: Callable[..., User]
) -> None:
    developer = make_user(role=DefaultRole.DEVELOPER)
    role_id = get_default_role(db_session, DefaultRole.DEVELOPER).id

    result = membership_service.change_role(
        db_session, ctx=_ctx(db_session, owner, workspace), user_id=developer.id, role_id=role_id
    )

    assert result.role_id == role_id


def test_the_last_owner_guard_lets_a_change_that_keeps_ownership_through(
    db_session: Session, workspace: Workspace, make_user: Callable[..., User]
) -> None:
    # Only the Owner role holds workspace.manage and change_role returns early for the same
    # role, so the guard's "keeps ownership" exit is exercised directly.
    only_owner = make_user(role=DefaultRole.OWNER)
    owner_role = get_default_role(db_session, DefaultRole.OWNER)
    membership = membership_service.active_membership(db_session, only_owner.id, workspace.id)
    assert membership is not None

    membership_service._ensure_not_last_owner(db_session, membership, keeps=owner_role)

    with pytest.raises(ConflictError) as raised:
        membership_service._ensure_not_last_owner(db_session, membership, keeps=None)
    assert raised.value.code == "last_owner"


def test_setting_the_same_project_role_twice_changes_nothing(
    db_session: Session,
    workspace: Workspace,
    project: Project,
    owner: User,
    make_user: Callable[..., User],
) -> None:
    developer = make_user(role=DefaultRole.DEVELOPER)
    role_id = get_default_role(db_session, DefaultRole.QA_ENGINEER).id
    ctx = _ctx(db_session, owner, workspace)
    first = membership_service.set_project_role(
        db_session, ctx=ctx, project=project, user_id=developer.id, role_id=role_id
    )

    again = membership_service.set_project_role(
        db_session, ctx=ctx, project=project, user_id=developer.id, role_id=role_id
    )

    assert again is first and again.role_override_id == role_id


def test_unused_uuid_is_not_a_role(db_session: Session) -> None:
    assert roles.get_custom_role(db_session, uuid.uuid4()) is None
