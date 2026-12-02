"""Decision rule edge paths (Parth — US-57, DR-23): issue facts, reviewer and owner validation,
and rules that would stop matching anything."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.core.permissions import DefaultRole
from app.models import DecisionRule, Issue, IssueRequirement, Project, Requirement, User
from app.services import decision_rules
from app.services.membership import get_default_role


def _rule(db: Session, project: Project, user: User) -> DecisionRule:
    return decision_rules.create(
        db, project, user, {"name": "Conflicts", "match_category": "Conflicting"}
    )


def test_an_issue_without_a_finding_is_decided_from_its_requirements(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    requirement = make_requirement(stakeholder_group="Finance", req_type="functional")
    issue = Issue(project_id=project.id, number=1, title="Unclear totals", labels=["billing"])
    db_session.add(issue)
    db_session.flush()
    db_session.add(IssueRequirement(issue_id=issue.id, requirement_id=requirement.id))
    db_session.commit()

    decision, facts = decision_rules.decision_for(db_session, issue, store=False)

    assert facts.category is None
    assert facts.labels == frozenset({"billing"})
    assert facts.groups == frozenset({"finance"})
    assert facts.req_types == frozenset({"functional"})
    assert decision.owner_kind == "requirement_owner"
    assert issue.decision is None  # store=False keeps it unresolved


@pytest.mark.parametrize(
    ("spec", "code"),
    [
        ({"kind": "role", "id": "not-a-uuid"}, "bad_reviewer"),
        ({"kind": "role", "id": str(uuid.uuid4())}, "unknown_role"),
        ({"kind": "group", "id": str(uuid.uuid4())}, "bad_reviewer"),
    ],
)
def test_invalid_reviewers_are_refused(
    db_session: Session, project: Project, spec: dict[str, str], code: str
) -> None:
    with pytest.raises(BadRequestError) as raised:
        decision_rules._check_spec(db_session, project, spec)

    assert raised.value.code == code


def test_a_role_can_be_the_decision_owner(
    db_session: Session, project: Project, user: User
) -> None:
    rule = _rule(db_session, project, user)
    analyst = get_default_role(db_session, DefaultRole.BUSINESS_ANALYST)

    decision_rules.apply(
        db_session, project, rule, {"owner_kind": "role", "owner_id": str(analyst.id)}
    )

    assert (rule.owner_kind, rule.owner_role_id, rule.owner_user_id) == (
        "role",
        analyst.id,
        None,
    )


def test_an_unknown_owner_kind_is_refused(
    db_session: Session, project: Project, user: User
) -> None:
    rule = _rule(db_session, project, user)

    with pytest.raises(BadRequestError) as raised:
        decision_rules.apply(db_session, project, rule, {"owner_kind": "committee"})

    assert raised.value.code == "bad_owner"


def test_an_update_that_leaves_a_rule_matching_nothing_is_refused(
    db_session: Session, project: Project, user: User
) -> None:
    rule = _rule(db_session, project, user)

    with pytest.raises(BadRequestError) as raised:
        decision_rules.update(db_session, project, user, rule, {"match_category": None})

    assert raised.value.code == "match_required"
