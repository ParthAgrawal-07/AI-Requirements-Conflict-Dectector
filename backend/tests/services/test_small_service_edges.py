"""Remaining edges of small services: unknown notification kinds and the inbox's workspace filter
(Madhav — US-38, CR-04), a reviewer a decision rule requires (Parth — US-35, US-57, FR-98),
removing a permission from a custom role (Parth — US-49, FR-78) and comparing baselines of two
projects (Parth — US-40, FR-73)."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.permissions import DefaultRole
from app.models import ChangeRequest, Project, Requirement, Review, User, Workspace
from app.models.baseline import Baseline
from app.notifications.service import NotificationService, Subject
from app.realtime import bus
from app.services import baselines, roles
from app.services.agreement import AgreementGuard
from app.services.decision_rules import Decision
from app.services.membership import add_member, get_default_role


def subject() -> Subject:
    return Subject(type="issue", id=uuid.uuid4(), key="ISS-1", title="ISS-1", url="/x")


def test_an_unknown_notification_kind_is_refused(db_session: Session, workspace: Workspace) -> None:
    with pytest.raises(ValueError, match="Unknown notification kind"):
        NotificationService(db_session).notify([], "gossip", workspace_id=workspace.id,
                                                subject=subject())  # fmt: skip


def test_the_inbox_can_be_limited_to_one_workspace(
    db_session: Session,
    workspace: Workspace,
    user: User,
    make_user: Callable[..., User],
    make_workspace: Callable[..., Workspace],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bus, "publish", lambda _event: None)
    other = make_workspace()
    add_member(db_session, workspace_id=other.id, user_id=user.id,
               role_id=get_default_role(db_session, DefaultRole.VIEWER).id)  # fmt: skip
    service = NotificationService(db_session)
    here = service.notify([user.id], "assigned", workspace_id=workspace.id, subject=subject())
    service.notify([user.id], "assigned", workspace_id=other.id, subject=subject())

    assert len(service.inbox(user.id)) == 2
    assert [n.id for n in service.inbox(user.id, workspace_id=workspace.id)] == [here[0].id]


def test_a_reviewer_the_rule_requires_must_approve(
    db_session: Session,
    project: Project,
    make_user: Callable[..., User],
    make_requirement: Callable[..., Requirement],
) -> None:
    proposer, security = make_user(), make_user()
    requirement = make_requirement(owner_id=proposer.id)
    change = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=1,
                           proposer_id=proposer.id, base_version=1, reason="r",
                           proposed_body="New.")  # fmt: skip
    change.decision = Decision(
        rule_id=str(uuid.uuid4()), rule_name="Security", is_default=False,
        owner_kind="requirement_owner",
        required_reviewers=[{"kind": "user", "id": str(security.id)},
                            {"kind": "user", "id": str(proposer.id)}],
    ).as_json()  # fmt: skip
    db_session.add(change)
    db_session.flush()
    db_session.add(Review(change_request_id=change.id, reviewer_id=security.id,
                          decision="approve", proposal_revision=1,
                          reviewed_base_version=1))  # fmt: skip
    db_session.commit()

    codes = [u.code for u in AgreementGuard(db_session).unmet(change)]

    # The security reviewer approved; the proposer cannot stand in for a required reviewer.
    assert codes.count("rule_reviewer_missing") == 1


def test_a_permission_can_be_removed_from_a_custom_role(
    db_session: Session, workspace: Workspace, make_user: Callable[..., User]
) -> None:
    owner = make_user(role=DefaultRole.OWNER)
    held = frozenset({"view", "req.propose"})
    role = roles.create_role(db_session, workspace_id=workspace.id, actor=owner,
                             actor_permissions=held, name="Writer", description=None,
                             permissions={"view", "req.propose"})  # fmt: skip

    updated = roles.update_role(db_session, role=role, actor=owner, actor_permissions=held,
                                permissions={"view"})  # fmt: skip

    assert updated.permission_names == frozenset({"view"})


def test_baselines_of_two_projects_cannot_be_compared(
    db_session: Session, project: Project, make_project: Callable[..., Project], user: User
) -> None:
    base = baselines.snapshot(db_session, project, user, label="v1")
    other = make_project()
    target = Baseline(project_id=other.id, label="v1", baseline_revision=0, requirement_count=0,
                      created_by=user.id)  # fmt: skip
    db_session.add(target)
    db_session.commit()
    with pytest.raises(ConflictError) as error:
        baselines.compare(db_session, base, target)
    assert error.value.code == "different_projects"
