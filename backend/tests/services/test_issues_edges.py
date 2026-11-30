"""Issue service edge paths: label limits, partial edits, reassignment, idempotent close and
reopen, issues of a missing project and auto issues that are re-pointed but stay closed (Dhavni —
US-52, FR-86, FR-87)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.core.permissions import DefaultRole
from app.models import (
    CandidatePair,
    Comment,
    Finding,
    FindingCategory,
    Issue,
    Project,
    Requirement,
    Severity,
    User,
)
from app.models.issue import CLOSED, MANUAL, OPEN
from app.services import issues
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture(autouse=True)
def events(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    published: list[Any] = []
    monkeypatch.setattr(issues.bus, "publish", published.append)
    return published


@pytest.fixture
def manager(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.BUSINESS_ANALYST)


@pytest.fixture
def ctx(db_session: Session, manager: User, project: Project) -> AccessContext:
    return build_access_context(db_session, manager, Scope(project.workspace_id, project.id))


def new_issue(db: Session, project: Project, author: User, **kw: Any) -> Issue:
    return issues.open_issue(db, project=project, author=author, title="Timeouts", body="Body",
                             **kw)  # fmt: skip


def orphan_issue(status: str = OPEN) -> Issue:
    return Issue(id=uuid.uuid4(), project_id=uuid.uuid4(), number=1, title="t", status=status)


def test_too_many_labels_are_refused(db_session: Session, project: Project, manager: User) -> None:
    with pytest.raises(BadRequestError) as error:
        new_issue(db_session, project, manager, labels=[f"l{i}" for i in range(11)])
    assert error.value.code == "too_many_labels"


def test_labels_are_cleaned_and_deduplicated(
    db_session: Session, project: Project, manager: User
) -> None:
    issue = new_issue(db_session, project, manager, labels=[" Bug ", "bug", "", "x" * 50])
    assert issue.labels == ["bug", "x" * 40]


def test_an_edit_of_the_body_only(
    db_session: Session, ctx: AccessContext, project: Project, manager: User
) -> None:
    issue = new_issue(db_session, project, manager)
    issues.update_issue(db_session, ctx, issue, title=" Timeouts ", body=" New body ")
    assert (issue.title, issue.body) == ("Timeouts", "New body")


def test_reassigning_removes_and_keeps_people(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    manager: User,
    make_user: Callable[..., User],
) -> None:
    first, second = make_user(), make_user()
    issue = new_issue(db_session, project, manager, assignees=[first.id], labels=["bug"])

    issues.update_issue(db_session, ctx, issue, assignees=[second.id])
    assert issues.assignee_ids(db_session, issue.id) == [second.id]

    issues.update_issue(db_session, ctx, issue, assignees=[second.id], labels=["bug"])
    assert issues.assignee_ids(db_session, issue.id) == [second.id] and issue.labels == ["bug"]

    issues.update_issue(db_session, ctx, issue, labels=["UX"])
    assert issues.assignee_ids(db_session, issue.id) == [second.id] and issue.labels == ["ux"]


def test_closing_twice_and_reopening_an_open_issue_change_nothing(
    db_session: Session, ctx: AccessContext, project: Project, manager: User, events: list[Any]
) -> None:
    issue = new_issue(db_session, project, manager)
    issues.close(db_session, issue, MANUAL, actor=manager)
    closed_at = issue.closed_at
    events.clear()

    issues.close(db_session, issue, "finding_resolved", actor=None)
    assert (issue.close_reason, issue.closed_at) == (MANUAL, closed_at)
    issues.reopen(db_session, issue, actor=manager)
    events.clear()
    issues.reopen(db_session, issue, actor=manager)
    assert issue.status == OPEN and events == []


def test_an_issue_of_a_missing_project_is_closed_reopened_and_commented_quietly(
    db_session: Session, user: User, events: list[Any]
) -> None:
    issue = orphan_issue()
    issues.close(db_session, issue, MANUAL, actor=None)
    assert (issue.status, issue.closed_by) == (CLOSED, None)
    issues.reopen(db_session, issue, actor=None)
    assert issue.status == OPEN
    comment = issues.add_comment(db_session, issue, user, " Note ")
    assert comment.body == "Note" and events == []


def test_a_finding_without_requirements_involves_none(db_session: Session) -> None:
    finding = Finding(category=FindingCategory.AMBIGUOUS, confidence=1, rationale="r")
    assert issues._involved(db_session, finding) == []


def test_no_question_is_added_without_an_issue_or_a_question(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()
    finding = Finding(project_id=project.id, requirement_id=requirement.id, confidence=0.9,
                      category=FindingCategory.AMBIGUOUS, rationale="r",
                      original_ai_output={})  # fmt: skip
    db_session.add(finding)
    db_session.commit()
    issues.add_question(db_session, finding)
    assert db_session.scalar(select(Comment.id)) is None


def test_a_manually_closed_auto_issue_follows_a_new_finding_but_stays_closed(
    db_session: Session,
    project: Project,
    make_user: Callable[..., User],
    make_requirement: Callable[..., Requirement],
) -> None:
    asha, ravi = make_user(), make_user()
    a = make_requirement("A.", source_req_id="REQ-1", owner_id=asha.id)
    b = make_requirement("B.", source_req_id="REQ-2", owner_id=ravi.id)
    first, second = CandidatePair.ordered(a.id, b.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.9)
    db_session.add(pair)
    db_session.flush()

    def finding() -> Finding:
        row = Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                      category=FindingCategory.CONFLICTING, severity=Severity.HIGH,
                      rationale="r", original_ai_output={})  # fmt: skip
        db_session.add(row)
        db_session.commit()
        return row

    old = finding()
    opener = issues.ConflictIssueOpener(db_session)
    issue = opener.on_finding(old)
    assert issue is not None
    issues.close(db_session, issue, MANUAL, actor=asha)
    old.is_stale = True
    new = finding()

    assert opener.on_finding(new) is issue
    assert issue.finding_id == new.id and issue.status == CLOSED
