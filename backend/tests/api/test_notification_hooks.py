"""Notification hooks (Madhav — US-38, FR-69, US-53): who is told what, best effort.

Unit tests with a stand-in session and a recording ``NotificationService``: each hook sends the
right recipients and subject, skips when there is nobody to tell, and — when the notification
fails — rolls back and swallows the error so the action it reports never fails.
"""

import logging
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.models import FindingCategory, Project, User
from app.models.notification import ASSIGNED, JOIN_REQUEST, MENTIONED, RESULTS, WATCHING
from app.notifications import hooks
from app.notifications.service import Subject

pytestmark = pytest.mark.unit

WORKSPACE = uuid.uuid4()
PROJECT = SimpleNamespace(id=uuid.uuid4(), workspace_id=WORKSPACE)


class _FakeSession:
    def __init__(self, rows: dict[type, object] | None = None, scalars: list[Any] | None = None):
        self.rows = rows or {}
        self._scalars = scalars or []
        self.rolled_back = False

    def get(self, model: type, _id: object) -> object:
        return self.rows.get(model)

    def scalars(self, _statement: object) -> Any:
        return _Rows(self._scalars)

    def rollback(self) -> None:
        self.rolled_back = True


class _Rows(list[Any]):
    def all(self) -> list[Any]:
        return list(self)


class _Recorder:
    calls: list[dict[str, Any]] = []
    fail = False

    def __init__(self, db: object) -> None:
        self.db = db

    def notify(self, users: Any, kind: str, **kwargs: Any) -> list[object]:
        if _Recorder.fail:
            raise RuntimeError("notification store down")
        _Recorder.calls.append({"users": set(users), "kind": kind, **kwargs})
        return []


@pytest.fixture(autouse=True)
def recorder(monkeypatch: pytest.MonkeyPatch) -> type[_Recorder]:
    _Recorder.calls = []
    _Recorder.fail = False
    monkeypatch.setattr(hooks, "NotificationService", _Recorder)
    return _Recorder


def _subject() -> Subject:
    return Subject("issue", uuid.uuid4(), "ISS-1", "ISS-1 changed", "/x")


# ── mentioned ────────────────────────────────────────────────────────────────────────────────
def test_mentioned_without_mentions_does_nothing(recorder: type[_Recorder]) -> None:
    message = SimpleNamespace(mentions=[], author_id=None, id=uuid.uuid4())
    hooks.mentioned(_FakeSession(), PROJECT, SimpleNamespace(), message)  # type: ignore[arg-type]
    assert recorder.calls == []


@pytest.mark.parametrize(
    ("author", "who"), [(SimpleNamespace(full_name="Ana"), "Ana"), (None, "The analysis")]
)
def test_mentioned_names_the_author_or_the_analysis(
    recorder: type[_Recorder], author: object, who: str
) -> None:
    riya = uuid.uuid4()
    message = SimpleNamespace(
        mentions=[str(riya)], author_id=uuid.uuid4() if author else None, id=uuid.uuid4()
    )
    channel = SimpleNamespace(id=uuid.uuid4(), name="general")
    db = _FakeSession({User: author} if author else {})
    hooks.mentioned(db, PROJECT, channel, message)  # type: ignore[arg-type]

    (call,) = recorder.calls
    assert call["users"] == {riya} and call["kind"] == MENTIONED
    assert call["subject"].title == f"{who} mentioned you in #general"
    assert call["message_id"] == message.id and call["channel_id"] == channel.id


def test_a_failed_mention_notification_is_rolled_back_and_logged(
    recorder: type[_Recorder], caplog: pytest.LogCaptureFixture
) -> None:
    recorder.fail = True
    message = SimpleNamespace(mentions=[str(uuid.uuid4())], author_id=None, id=uuid.uuid4())
    db = _FakeSession()
    with caplog.at_level(logging.ERROR, logger=hooks.__name__):
        hooks.mentioned(db, PROJECT, SimpleNamespace(id=uuid.uuid4(), name="g"), message)  # type: ignore[arg-type]
    assert db.rolled_back is True
    assert "Mention notifications" in caplog.text


# ── assigned ─────────────────────────────────────────────────────────────────────────────────
def test_assigned_to_nobody_does_nothing(recorder: type[_Recorder]) -> None:
    hooks.assigned(_FakeSession(), SimpleNamespace(), [], actor_id=None)  # type: ignore[arg-type]
    assert recorder.calls == []


def test_assigned_tells_the_assignees(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    issue = SimpleNamespace(id=uuid.uuid4(), project_id=PROJECT.id, number=4)
    monkeypatch.setattr(
        hooks.subjects,
        "issue",
        lambda db, row, title: Subject("issue", row.id, "ISS-4", title, "/"),
    )
    who = uuid.uuid4()
    hooks.assigned(_FakeSession({Project: PROJECT}), issue, [who], actor_id=None)  # type: ignore[arg-type]
    (call,) = recorder.calls
    assert call["users"] == {who} and call["kind"] == ASSIGNED and call["issue_id"] == issue.id


def test_a_failed_assignment_notification_is_rolled_back(recorder: type[_Recorder]) -> None:
    recorder.fail = True
    issue = SimpleNamespace(id=uuid.uuid4(), project_id=PROJECT.id, number=4)
    db = _FakeSession({Project: PROJECT})
    hooks.assigned(db, issue, [uuid.uuid4()], actor_id=None)  # type: ignore[arg-type]
    assert db.rolled_back is True


# ── join_requested ───────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("newcomer", "title"),
    [(SimpleNamespace(full_name="Neha"), "Neha asks to join"), (None, "Someone asks to join")],
)
def test_join_requested_tells_the_managers(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch, newcomer: object, title: str
) -> None:
    manager = uuid.uuid4()
    monkeypatch.setattr(hooks, "_managers", lambda db, ws, project: {manager})
    request = SimpleNamespace(
        id=uuid.uuid4(), user_id=uuid.uuid4(), workspace_id=WORKSPACE, project_id=None
    )
    hooks.join_requested(_FakeSession({User: newcomer}), request)  # type: ignore[arg-type]
    (call,) = recorder.calls
    assert call["users"] == {manager} and call["kind"] == JOIN_REQUEST
    assert call["subject"].title == title


def test_a_failed_join_request_notification_is_rolled_back(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder.fail = True
    monkeypatch.setattr(hooks, "_managers", lambda db, ws, project: set())
    request = SimpleNamespace(
        id=uuid.uuid4(), user_id=uuid.uuid4(), workspace_id=WORKSPACE, project_id=None
    )
    db = _FakeSession()
    hooks.join_requested(db, request)  # type: ignore[arg-type]
    assert db.rolled_back is True


# ── results_for_run ──────────────────────────────────────────────────────────────────────────
def test_results_for_run_tells_each_owner_per_finding(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = uuid.uuid4()
    finding = SimpleNamespace(
        id=uuid.uuid4(), project_id=PROJECT.id, category=FindingCategory.DUPLICATE
    )
    requirements = [
        SimpleNamespace(id=uuid.uuid4(), owner_id=owner, source_req_id="REQ-1"),
        SimpleNamespace(id=uuid.uuid4(), owner_id=None, source_req_id="REQ-2"),
    ]
    monkeypatch.setattr(hooks, "involved_requirements", lambda db, f: requirements)
    run = SimpleNamespace(id=uuid.uuid4(), project_id=PROJECT.id)
    db = _FakeSession({Project: PROJECT}, scalars=[finding])
    hooks.results_for_run(db, run)  # type: ignore[arg-type]

    (call,) = recorder.calls
    assert call["users"] == {owner} and call["kind"] == RESULTS
    assert call["subject"].title == f"{FindingCategory.DUPLICATE.value} found on REQ-1 & REQ-2"
    assert call["requirement_ids"] == [str(r.id) for r in requirements]


def test_a_failed_results_notification_is_rolled_back(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder.fail = True
    finding = SimpleNamespace(
        id=uuid.uuid4(), project_id=PROJECT.id, category=FindingCategory.DUPLICATE
    )
    monkeypatch.setattr(hooks, "involved_requirements", lambda db, f: [])
    db = _FakeSession({Project: PROJECT}, scalars=[finding])
    hooks.results_for_run(db, SimpleNamespace(id=uuid.uuid4(), project_id=PROJECT.id))  # type: ignore[arg-type]
    assert db.rolled_back is True


# ── watchers ─────────────────────────────────────────────────────────────────────────────────
def test_watchers_minus_the_excluded_are_told(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import social

    told, excluded = uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(social, "watcher_ids", lambda db, t, i: {told, excluded})
    subject = _subject()
    hooks.watchers(
        _FakeSession(), PROJECT, "issue", subject.id, subject,  # type: ignore[arg-type]
        actor_id=None, exclude=[excluded], issue_id=subject.id,
    )  # fmt: skip
    (call,) = recorder.calls
    assert call["users"] == {told} and call["kind"] == WATCHING
    assert call["issue_id"] == subject.id


def test_no_watchers_left_means_no_notification(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import social

    only = uuid.uuid4()
    monkeypatch.setattr(social, "watcher_ids", lambda db, t, i: {only})
    subject = _subject()
    hooks.watchers(
        _FakeSession(), PROJECT, "issue", subject.id, subject, actor_id=None, exclude=[only]
    )  # type: ignore[arg-type]
    assert recorder.calls == []


def test_a_failed_watcher_notification_is_rolled_back(
    recorder: type[_Recorder], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import social

    recorder.fail = True
    monkeypatch.setattr(social, "watcher_ids", lambda db, t, i: {uuid.uuid4()})
    subject = _subject()
    db = _FakeSession()
    hooks.watchers(db, PROJECT, "issue", subject.id, subject, actor_id=None)  # type: ignore[arg-type]
    assert db.rolled_back is True
