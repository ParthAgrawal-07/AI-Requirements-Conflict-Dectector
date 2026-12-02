"""Requirement post edge paths: a channel without a project, a suggestion without the proposal it
supersedes, another project's channel and a group name that is no channel name (Bansil — US-30,
US-36, US-45, FR-55, FR-59)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, NotFoundError
from app.intake import posts
from app.intake.schemas import ComposerFields
from app.models import Channel, Project, User

FIELDS: dict[str, Any] = {
    "template": "event_driven",
    "slots": {
        "trigger": "the user is inactive for 5 minutes",
        "system": "mobile app",
        "response": "log the user out",
    },
    "type": "functional",
    "priority": "must",
}


def fields(**extra: Any) -> ComposerFields:
    return ComposerFields.model_validate({**FIELDS, **extra})


@pytest.fixture
def general(db_session: Session, project: Project) -> Channel:
    channel = Channel(project_id=project.id, name="general", is_default=True)
    db_session.add(channel)
    db_session.commit()
    return channel


def test_a_channel_without_a_project_is_not_found(db_session: Session, user: User) -> None:
    orphan = Channel(id=uuid.uuid4(), project_id=uuid.uuid4(), name="ghost")
    with pytest.raises(NotFoundError):
        posts.post_requirement(db_session, channel=orphan, author=user, fields=fields())


def test_a_post_from_a_suggestion_must_name_what_it_supersedes(
    db_session: Session, general: Channel, user: User
) -> None:
    with pytest.raises(BadRequestError) as error:
        posts.post_requirement(db_session, channel=general, author=user, fields=fields(),
                               source_suggestion_id=uuid.uuid4())  # fmt: skip
    assert error.value.code == "supersedes_required"


def test_another_projects_channel_is_not_found(
    db_session: Session, project: Project, user: User, make_project: Callable[..., Project]
) -> None:
    elsewhere = Channel(project_id=make_project().id, name="general")
    db_session.add(elsewhere)
    db_session.commit()
    with pytest.raises(NotFoundError):
        posts.target_channel(db_session, project, user, fields(channel_id=str(elsewhere.id)))


def test_a_group_that_is_no_channel_name_posts_to_general(
    db_session: Session, project: Project, general: Channel, user: User
) -> None:
    chosen = posts.target_channel(db_session, project, user, fields(stakeholder_group="!!!"))
    assert chosen.id == general.id


def test_a_chosen_channel_of_this_project_is_used(
    db_session: Session, project: Project, general: Channel, user: User
) -> None:
    security = Channel(project_id=project.id, name="security")
    db_session.add(security)
    db_session.commit()
    chosen = posts.target_channel(db_session, project, user, fields(channel_id=str(security.id)))
    assert chosen.id == security.id
