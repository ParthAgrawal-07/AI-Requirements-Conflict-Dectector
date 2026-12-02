"""Review policy and review edge paths: rule-named reviewers, affected owners further away, an
optional request turned required, best-effort notification, who may add reviewers and inline
offsets (Parth — US-35, FR-65, FR-66, FR-98, SX-13; Madhav — US-57)."""

import uuid
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ForbiddenError
from app.core.permissions import DefaultRole
from app.models import ChangeRequest, Notification, Project, Requirement, RequirementState, User
from app.search.relations import RelationKind
from app.services import reviews
from app.services.access import AccessContext, Scope, build_access_context
from app.services.decision_rules import Decision


class People:
    def __init__(self, make_user: Callable[..., User]) -> None:
        self.owner = make_user(role=DefaultRole.DEVELOPER)
        self.proposer = make_user(role=DefaultRole.DEVELOPER)
        self.required = make_user(role=DefaultRole.DEVELOPER)
        self.optional = make_user(role=DefaultRole.DEVELOPER)
        self.near = make_user(role=DefaultRole.DEVELOPER)
        self.far = make_user(role=DefaultRole.DEVELOPER)
        self.viewer = make_user(role=DefaultRole.VIEWER)


@pytest.fixture
def people(make_user: Callable[..., User]) -> People:
    return People(make_user)


@pytest.fixture
def change_request(
    db_session: Session,
    project: Project,
    people: People,
    make_requirement: Callable[..., Requirement],
) -> ChangeRequest:
    requirement = make_requirement("Sessions end after 30 minutes.", source_req_id="REQ-1",
                                   owner_id=people.owner.id,
                                   state=RequirementState.APPROVED)  # fmt: skip
    row = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=1,
                        proposer_id=people.proposer.id, base_version=1, reason="r",
                        proposed_body="Short.")  # fmt: skip
    db_session.add(row)
    db_session.commit()
    return row


def ctx_for(db: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db, user, Scope(project.workspace_id, project.id))


def test_reviewers_named_by_a_rule_and_owners_further_away(
    db_session: Session,
    project: Project,
    people: People,
    change_request: ChangeRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_request.decision = Decision(
        rule_id=str(uuid.uuid4()), rule_name="Security", is_default=False,
        owner_kind="requirement_owner",
        required_reviewers=[{"kind": "user", "id": str(people.required.id)}],
        optional_reviewers=[{"kind": "user", "id": str(people.optional.id)}],
    ).as_json()  # fmt: skip
    db_session.commit()

    def affected(owner: User, depth: int, relation: RelationKind) -> SimpleNamespace:
        return SimpleNamespace(owner_id=owner.id, depth=depth, relation=relation)

    impact = SimpleNamespace(
        affected=[
            affected(people.near, 1, RelationKind.DEPENDS_ON),
            affected(people.far, 2, RelationKind.CONFLICT),
        ]
    )
    monkeypatch.setattr(reviews.ImpactAnalyzer, "analyse", lambda self, *a, **k: impact)

    wanted = {w.reviewer_id: w for w in reviews.ReviewPolicy(db_session).reviewers(change_request)}

    assert (wanted[people.owner.id].required, wanted[people.owner.id].reason) == (True, "owner")
    assert (wanted[people.required.id].required, wanted[people.required.id].reason) == (
        True,
        "decision_rule",
    )
    assert (wanted[people.optional.id].required, wanted[people.optional.id].reason) == (
        False,
        "decision_rule",
    )
    for person in (people.near, people.far):
        assert (wanted[person.id].required, wanted[person.id].reason) == (False, "transitive")


def test_an_optional_request_becomes_required_when_the_policy_asks(
    db_session: Session, project: Project, people: People, change_request: ChangeRequest
) -> None:
    proposer = ctx_for(db_session, people.proposer, project)
    reviews.add_reviewer(db_session, proposer, change_request, people.owner.id)
    again = reviews.add_reviewer(db_session, proposer, change_request, people.owner.id)
    assert (again.required, again.reason) == (False, "requested")

    rows = {r.reviewer_id: r for r in reviews.ReviewPolicy(db_session).request(change_request)}

    assert (rows[people.owner.id].required, rows[people.owner.id].reason) == (True, "owner")


def test_a_failed_review_notification_is_rolled_back(
    db_session: Session,
    people: People,
    change_request: ChangeRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.notifications.service import NotificationService

    def refuse(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("inbox down")

    monkeypatch.setattr(NotificationService, "notify", refuse)
    reviews.notify_review_requested(db_session, change_request, [people.owner.id])
    assert db_session.query(Notification).count() == 0


def test_who_may_add_a_reviewer(
    db_session: Session, project: Project, people: People, change_request: ChangeRequest
) -> None:
    with pytest.raises(ForbiddenError):
        reviews.add_reviewer(db_session, ctx_for(db_session, people.owner, project),
                             change_request, people.far.id)  # fmt: skip
    with pytest.raises(BadRequestError) as error:
        reviews.add_reviewer(db_session, ctx_for(db_session, people.proposer, project),
                             change_request, people.viewer.id)  # fmt: skip
    assert error.value.code == "not_a_reviewer"


def test_an_inline_comment_past_the_proposal_is_refused(
    db_session: Session, project: Project, people: People, change_request: ChangeRequest
) -> None:
    with pytest.raises(BadRequestError) as error:
        reviews.review(db_session, ctx_for(db_session, people.owner, project), change_request,
                       decision="comment",
                       proposal_revision=change_request.proposal_revision,
                       base_version=change_request.base_version,
                       inline=[{"start_offset": 0, "end_offset": 99, "body": "x"}])  # fmt: skip
    assert error.value.code == "bad_offsets"
