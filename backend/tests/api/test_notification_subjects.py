"""Notification subjects (Madhav — US-38, CR-04): keys, titles and client routes, never text.

Unit tests with a stand-in session: each builder links into its project, and falls back to the
client root when the project is gone (a deleted project must not break the inbox).
"""

import uuid
from types import SimpleNamespace

import pytest

from app.models import FindingCategory
from app.notifications import subjects

pytestmark = pytest.mark.unit

WORKSPACE = uuid.uuid4()
PROJECT = SimpleNamespace(id=uuid.uuid4(), workspace_id=WORKSPACE)


class _FakeSession:
    """``db.get`` answering from a dict keyed by model name; anything missing is ``None``."""

    def __init__(self, **rows: object) -> None:
        self.rows = rows

    def get(self, model: type, _id: object) -> object:
        return self.rows.get(model.__name__)


def _base() -> str:
    return f"/w/{WORKSPACE}/p/{PROJECT.id}"


def test_requirement_label_prefers_the_source_id_then_a_short_id() -> None:
    rid = uuid.uuid4()
    assert subjects.requirement_label(None) == "a requirement"
    with_source = SimpleNamespace(id=rid, source_req_id="REQ-014")
    assert subjects.requirement_label(with_source) == "REQ-014"  # type: ignore[arg-type]
    without = SimpleNamespace(id=rid, source_req_id=None)
    assert subjects.requirement_label(without) == f"requirement {str(rid)[:8]}"  # type: ignore[arg-type]


@pytest.mark.parametrize("project_exists", [True, False])
def test_change_request_subject(project_exists: bool) -> None:
    row = SimpleNamespace(
        id=uuid.uuid4(), project_id=PROJECT.id, requirement_id=uuid.uuid4(), number=3
    )
    db = _FakeSession(
        Project=PROJECT if project_exists else None,
        Requirement=SimpleNamespace(id=row.requirement_id, source_req_id="REQ-7"),
    )
    subject = subjects.change_request(db, row, "Review requested: {key} on {requirement}")  # type: ignore[arg-type]
    assert subject.type == "change_request" and subject.id == row.id
    assert subject.key == "RCR-3"
    assert subject.title == "Review requested: RCR-3 on REQ-7"
    assert subject.url == (f"{_base()}/changes/{row.id}" if project_exists else "/")


@pytest.mark.parametrize("project_exists", [True, False])
def test_issue_subject(project_exists: bool) -> None:
    row = SimpleNamespace(id=uuid.uuid4(), project_id=PROJECT.id, number=4)
    db = _FakeSession(Project=PROJECT if project_exists else None)
    subject = subjects.issue(db, row, "{key} was assigned to you")  # type: ignore[arg-type]
    assert (subject.type, subject.key, subject.title) == (
        "issue",
        "ISS-4",
        "ISS-4 was assigned to you",
    )
    assert subject.url == (f"{_base()}/issues/{row.id}" if project_exists else "/")


@pytest.mark.parametrize(
    ("project_exists", "labels", "key"),
    [(True, ["REQ-1", "REQ-2"], "REQ-1 & REQ-2"), (False, [], "a finding")],
)
def test_finding_subject(project_exists: bool, labels: list[str], key: str) -> None:
    row = SimpleNamespace(
        id=uuid.uuid4(), project_id=PROJECT.id, category=FindingCategory.CONFLICTING
    )
    db = _FakeSession(Project=PROJECT if project_exists else None)
    subject = subjects.finding(db, row, labels, "{category} found on {key}")  # type: ignore[arg-type]
    assert subject.key == key
    assert subject.title == f"{FindingCategory.CONFLICTING.value} found on {key}"
    assert subject.url == (f"{_base()}/findings?finding={row.id}" if project_exists else "/")


def test_message_and_join_request_subjects_link_to_their_screens() -> None:
    channel_id, message_id, request_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    message = subjects.message(PROJECT, channel_id, message_id, "Ana mentioned you")  # type: ignore[arg-type]
    assert message.url == f"{_base()}/channels/{channel_id}?message={message_id}"
    assert (message.type, message.id, message.key) == ("message", message_id, "message")

    join = subjects.join_request(WORKSPACE, request_id, "Bo asks to join")
    assert join.url == f"/w/{WORKSPACE}/members?tab=requests"
    assert (join.type, join.id, join.title) == ("join_request", request_id, "Bo asks to join")
