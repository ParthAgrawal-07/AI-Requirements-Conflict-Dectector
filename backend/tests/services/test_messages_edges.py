"""Message service edge paths: lookups, cursors, threads, mention parsing, archived channels,
system cards and the defensive checks (Dhavni — US-29, US-31, FR-51, FR-52, NFR-24)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models import Channel, Message, MessageKind, Project, User
from app.services import messages as service


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    published: list[Any] = []
    monkeypatch.setattr(service.bus, "publish", published.append)
    return published


@pytest.fixture
def channel(db_session: Session, project: Project) -> Channel:
    row = Channel(project_id=project.id, name=f"c-{uuid.uuid4().hex[:6]}")
    db_session.add(row)
    db_session.commit()
    return row


def post(db: Session, channel: Channel, author: User, body: str = "Hello", **kw: Any) -> Message:
    return service.post_message(db, channel=channel, author=author, body=body, **kw)


def test_an_unknown_message_is_not_found(db_session: Session, user: User) -> None:
    with pytest.raises(NotFoundError):
        service.get_message(db_session, uuid.uuid4(), user)


@pytest.mark.usefixtures("events")
def test_before_and_after_together_are_refused(
    db_session: Session, channel: Channel, user: User
) -> None:
    message = post(db_session, channel, user)
    cursor = service.encode_cursor(message)
    with pytest.raises(BadRequestError) as error:
        service.list_messages(db_session, channel=channel, before=cursor, after=cursor)
    assert error.value.code == "invalid_cursor"


@pytest.mark.usefixtures("events")
def test_a_reply_is_not_a_thread_root(db_session: Session, channel: Channel, user: User) -> None:
    root = post(db_session, channel, user)
    reply = post(db_session, channel, user, "Re", parent_id=root.id)
    with pytest.raises(ConflictError) as error:
        service.get_thread(db_session, root=reply, channel=channel)
    assert error.value.code == "not_a_root"


@pytest.mark.usefixtures("events")
def test_nobody_replies_to_a_deleted_message(
    db_session: Session, channel: Channel, user: User
) -> None:
    root = post(db_session, channel, user)
    service.delete_message(db_session, message=root, channel=channel, user=user)
    with pytest.raises(ConflictError) as error:
        post(db_session, channel, user, "Re", parent_id=root.id)
    assert error.value.code == "message_deleted"


def test_mentions_skip_malformed_ids_and_stop_at_the_limit(
    db_session: Session,
    channel: Channel,
    project: Project,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = make_user(), make_user()
    malformed = "<@" + "-" * 36 + ">"
    body = f"{malformed} <@{first.id}> <@{first.id}> <@{second.id}>"
    monkeypatch.setattr(service, "MAX_MENTIONS", 1)

    found = service.parse_mentions(db_session, channel, project.workspace_id, body)

    assert found == [str(first.id)]


def test_a_system_message_can_wait_for_the_callers_commit(
    db_session: Session, channel: Channel, events: list[Any]
) -> None:
    message = service.post_system_message(db_session, channel=channel, body="Analysing…",
                                          kind=MessageKind.SYSTEM, commit=False)  # fmt: skip
    assert message.id is not None and message.author_id is None
    assert events == []


def test_a_system_message_of_a_missing_channel_is_not_found(db_session: Session) -> None:
    orphan = Message(channel_id=uuid.uuid4(), kind=MessageKind.SYSTEM, body="x", mentions=[])
    with pytest.raises(NotFoundError):
        service.update_system_message(db_session, message=orphan, body="y", payload=None)


def test_a_channel_without_a_project_is_not_found(db_session: Session) -> None:
    orphan = Channel(id=uuid.uuid4(), project_id=uuid.uuid4(), name="x")
    with pytest.raises(NotFoundError):
        service._project(db_session, orphan)


def test_archived_channels_take_no_edits_or_deletes(
    db_session: Session, channel: Channel, user: User, events: list[Any]
) -> None:
    message = post(db_session, channel, user)
    channel.archived_at = datetime.now(UTC)
    db_session.commit()
    for action in (
        lambda: service.edit_message(
            db_session, message=message, channel=channel, user=user, body="Edited"
        ),  # fmt: skip
        lambda: service.delete_message(db_session, message=message, channel=channel, user=user),
    ):
        with pytest.raises(ConflictError) as error:
            action()
        assert error.value.code == "channel_archived"
    assert message.body == "Hello" and message.deleted_at is None


def test_an_edit_to_the_same_text_changes_nothing(
    db_session: Session, channel: Channel, user: User, events: list[Any]
) -> None:
    message = post(db_session, channel, user)
    events.clear()
    same = service.edit_message(db_session, message=message, channel=channel, user=user,
                                body="  Hello ")  # fmt: skip
    assert same.edited_at is None and events == []


@pytest.mark.usefixtures("events")
def test_reply_counts_ignore_a_row_without_a_parent(
    db_session: Session, channel: Channel, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    message = post(db_session, channel, user)
    real_execute = db_session.execute

    def execute(statement: Any, *args: Any, **kwargs: Any) -> Any:
        if "count" in str(statement):
            return iter([(None, 3, None)])
        return real_execute(statement, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", execute)
    view = service.view_of(db_session, channel, message)
    assert (view.reply_count, view.last_reply_at) == (0, None)
