"""Social service edge paths: unknown subjects, input limits, empty watcher lookups and a failed
notification (Madhav — US-53, FR-80, FR-90, FR-91, DR-17, DR-19)."""

import logging
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, NotFoundError
from app.models import Comment, Project, Requirement, User
from app.notifications.service import NotificationService
from app.services import social


@pytest.fixture
def requirement(make_requirement: Callable[..., Requirement]) -> Requirement:
    return make_requirement(source_req_id="REQ-1")


@pytest.mark.parametrize("subject_type", ["requirement", "issue", "change_request", "channel"])
def test_an_unknown_subject_has_no_project(db_session: Session, subject_type: str) -> None:
    with pytest.raises(NotFoundError):
        social.project_of(db_session, subject_type, uuid.uuid4())


@pytest.mark.parametrize(("body", "code"), [("   ", "empty_comment"), ("x" * 5001, "too_long")])
def test_bad_comments_are_refused(
    db_session: Session, requirement: Requirement, user: User, body: str, code: str
) -> None:
    with pytest.raises(BadRequestError) as error:
        social.add_comment(db_session, requirement, user, body)
    assert error.value.code == code
    assert social.comment_count(db_session, requirement.id) == 0


@pytest.mark.parametrize(
    ("subject_type", "stance", "reason", "code"),
    [
        ("issue", "support", None, "invalid_vote"),
        ("requirement", "maybe", None, "invalid_vote"),
        ("requirement", "support", "x" * 1001, "too_long"),
    ],
)
def test_bad_votes_are_refused(
    db_session: Session,
    project: Project,
    requirement: Requirement,
    user: User,
    subject_type: str,
    stance: str,
    reason: str | None,
    code: str,
) -> None:
    with pytest.raises(BadRequestError) as error:
        social.set_vote(db_session, project, subject_type, requirement.id, user, stance, reason)
    assert error.value.code == code
    assert social.tally(db_session, "requirement", requirement.id).votes == []


def test_an_unknown_subject_cannot_be_watched(
    db_session: Session, project: Project, requirement: Requirement, user: User
) -> None:
    with pytest.raises(BadRequestError) as error:
        social.watch(db_session, project, "channel", requirement.id, user)
    assert error.value.code == "invalid_subject"


def test_no_requirements_have_no_watchers(db_session: Session) -> None:
    assert social.watchers_of_requirements(db_session, iter([])) == set()


def test_an_unknown_link_kind_is_refused(
    db_session: Session, make_requirement: Callable[..., Requirement], user: User
) -> None:
    a, b = make_requirement("A."), make_requirement("B.")
    with pytest.raises(BadRequestError) as error:
        social.add_link(db_session, a, b.id, "blocks", user)
    assert error.value.code == "invalid_link"


def test_a_failed_notification_never_fails_the_comment(
    db_session: Session,
    make_user: Callable[..., User],
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    owner, author = make_user(), make_user()
    requirement = make_requirement("Owned.", owner_id=owner.id, source_req_id="REQ-7")
    monkeypatch.setattr(social.bus, "publish", lambda _event: None)

    def refuse(*_a: object, **_k: object) -> None:
        raise RuntimeError("inbox down")

    monkeypatch.setattr(NotificationService, "notify", refuse)
    with caplog.at_level(logging.ERROR, logger="app.services.social"):
        comment = social.add_comment(db_session, requirement, author, " Looks right ")

    assert comment.body == "Looks right"
    assert db_session.scalar(select(Comment.id)) == comment.id
    assert f"Notifications about requirement {requirement.id} failed" in caplog.text
