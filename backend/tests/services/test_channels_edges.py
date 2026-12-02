"""Channel service edge paths (Madhav — US-28, FR-50, ADR-12): public lists, partial updates,
taken names, idempotent archive and member changes, and the defensive project lookup."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.permissions import DefaultRole
from app.models import Channel, Project, User
from app.services import channels as service


@pytest.fixture
def manager(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.PROJECT_MANAGER)


def test_a_public_channel_takes_no_member_list(
    db_session: Session, project: Project, manager: User, make_user: Callable[..., User]
) -> None:
    with pytest.raises(ConflictError, match="no member list"):
        service.create_channel(
            db_session,
            project=project,
            creator=manager,
            name="open",
            member_ids=[make_user().id],
        )


def test_an_update_without_a_name_or_topic_changes_nothing(
    db_session: Session, project: Project, manager: User
) -> None:
    channel = service.create_channel(
        db_session, project=project, creator=manager, name="design", topic="UI"
    )

    updated = service.update_channel(
        db_session, channel=channel, actor=manager, name=None, topic=None
    )
    same_name = service.update_channel(
        db_session, channel=channel, actor=manager, name="design", topic=None
    )

    assert (updated.name, updated.topic) == ("design", "UI")
    assert (same_name.name, same_name.topic) == ("design", "UI")


def test_renaming_to_a_taken_name_is_a_conflict(
    db_session: Session, project: Project, manager: User
) -> None:
    service.create_channel(db_session, project=project, creator=manager, name="design")
    other = service.create_channel(db_session, project=project, creator=manager, name="qa")

    with pytest.raises(ConflictError, match="already has a channel"):
        service.update_channel(db_session, channel=other, actor=manager, name="design", topic=None)


def test_archiving_twice_is_harmless(db_session: Session, project: Project, manager: User) -> None:
    channel = service.create_channel(db_session, project=project, creator=manager, name="old")
    service.archive_channel(db_session, channel=channel, actor=manager)
    archived_at = channel.archived_at

    again = service.archive_channel(db_session, channel=channel, actor=manager)

    assert again.archived_at == archived_at


def test_listing_someone_twice_returns_the_existing_row(
    db_session: Session, project: Project, manager: User, make_user: Callable[..., User]
) -> None:
    colleague = make_user()
    channel = service.create_channel(
        db_session, project=project, creator=manager, name="secret", is_private=True
    )
    first = service.add_member(db_session, channel=channel, actor=manager, user_id=colleague.id)

    second = service.add_member(db_session, channel=channel, actor=manager, user_id=colleague.id)

    assert second is first
    assert [m.user_id for m in service.list_members(db_session, channel)].count(colleague.id) == 1


def test_only_workspace_members_can_be_listed(
    db_session: Session, project: Project, manager: User, make_user: Callable[..., User]
) -> None:
    outsider = make_user(role=None)
    channel = service.create_channel(
        db_session, project=project, creator=manager, name="secret", is_private=True
    )

    with pytest.raises(NotFoundError, match="not a member of the workspace"):
        service.add_member(db_session, channel=channel, actor=manager, user_id=outsider.id)


def test_removing_someone_not_listed_is_404(
    db_session: Session, project: Project, manager: User, make_user: Callable[..., User]
) -> None:
    channel = service.create_channel(
        db_session, project=project, creator=manager, name="secret", is_private=True
    )

    with pytest.raises(NotFoundError, match="not listed"):
        service.remove_member(db_session, channel=channel, actor=manager, user_id=make_user().id)


def test_a_channel_without_a_project_reads_as_missing(db_session: Session) -> None:
    orphan = Channel(id=uuid.uuid4(), project_id=uuid.uuid4(), name="ghost")

    with pytest.raises(NotFoundError, match="Channel not found"):
        service._project(db_session, orphan)
