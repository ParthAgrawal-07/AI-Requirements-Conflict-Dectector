"""More defensive not-found guards (US-27, ``docs/contracts/permissions.md``), as in
``test_defensive_guards``: each handler re-reads the row the access layer resolved and answers 404
rather than crash if it vanished in between. Also the branches that only a vanished row reaches:
a clarification answered after its finding is gone, checks re-run for a change request whose
project is gone, and the versions of a requirement deleted mid-request."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.api import (
    ai_feedback,
    clarifications,
    compliance,
    consequences,
    context,
    exports,
    findings,
    requirements,
    severity,
    srs,
    timeline,
)
from app.core.errors import NotFoundError
from app.models import Baseline, ChangeRequest, Clarification
from app.services.analytics import Filters

pytestmark = pytest.mark.unit


class _Session:
    """A session holding only ``rows`` (by model); every query finds nothing."""

    def __init__(self, rows: dict[type, Any] | None = None, scalar: Any = None) -> None:
        self._rows = rows or {}
        self._scalar = scalar
        self.commits = 0
        self.added: list[object] = []

    def get(self, model: type, _id: object) -> Any:
        return self._rows.get(model)

    def scalar(self, _statement: object) -> Any:
        return self._scalar

    def scalars(self, _statement: object) -> list[Any]:
        return []

    def add(self, row: object) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1


DB = _Session()
ID = uuid.uuid4()
CTX = SimpleNamespace(
    user=SimpleNamespace(id=uuid.uuid4()),
    workspace_id=uuid.uuid4(),
    project_id=uuid.uuid4(),
    can=lambda permission, **_: True,
)
ORPHAN_BASELINE = _Session({Baseline: SimpleNamespace(project_id=uuid.uuid4())})

GUARDS: list[tuple[str, Callable[[], object]]] = [
    ("srs._document", lambda: srs._document(DB, ID)),  # type: ignore[arg-type]
    ("srs._project", lambda: srs._project(DB, ID)),  # type: ignore[arg-type]
    ("exports._baseline", lambda: exports._baseline(DB, ID)),  # type: ignore[arg-type]
    (
        "exports._baseline without its project",
        lambda: exports._baseline(ORPHAN_BASELINE, ID),  # type: ignore[arg-type]
    ),
    ("exports._project", lambda: exports._project(DB, ID)),  # type: ignore[arg-type]
    ("compliance._project", lambda: compliance._project(DB, ID)),  # type: ignore[arg-type]
    (
        "compliance.put_protection",
        lambda: compliance.put_protection(ID, None, CTX, DB),  # type: ignore[arg-type]
    ),
    ("severity.set_severity", lambda: severity.set_severity(ID, None, CTX, DB)),  # type: ignore[arg-type]
    ("ai_feedback._project", lambda: ai_feedback._project(DB, ID)),  # type: ignore[arg-type]
    ("timeline.get_timeline", lambda: timeline.get_timeline(ID, CTX, DB)),  # type: ignore[arg-type]
    ("findings.list_findings", lambda: findings.list_findings(ID, CTX, DB, Filters())),  # type: ignore[arg-type]
    ("requirements._detail", lambda: requirements._detail(DB, CTX, ID)),  # type: ignore[arg-type]
    (
        "context.draft_context",
        lambda: context.draft_context(ID, SimpleNamespace(document_id=ID), CTX, DB),  # type: ignore[arg-type]
    ),
    (
        "clarifications.request_clarification",
        lambda: clarifications.request_clarification(ID, CTX, DB),  # type: ignore[arg-type]
    ),
    (
        "clarifications.answer_clarification",
        lambda: clarifications.answer_clarification(ID, None, CTX, DB),  # type: ignore[arg-type]
    ),
]


@pytest.mark.parametrize("call", [c for _, c in GUARDS], ids=[n for n, _ in GUARDS])
def test_a_vanished_row_is_a_404_not_a_crash(call: Callable[[], object]) -> None:
    with pytest.raises(NotFoundError):
        call()


def test_an_answer_whose_finding_vanished_is_saved_without_history() -> None:
    clarification = Clarification(
        id=uuid.uuid4(),
        finding_id=uuid.uuid4(),
        question="Which timeout applies?",
        created_at=datetime.now(UTC),
    )
    db = _Session(scalar=clarification)

    read = clarifications.answer_clarification(
        clarification.id,
        SimpleNamespace(resolution="30 minutes"),  # type: ignore[arg-type]
        CTX,  # type: ignore[arg-type]
        db,  # type: ignore[arg-type]
    )

    assert read.answered is True and read.resolution == "30 minutes"
    assert read.resolved_by == CTX.user.id
    assert db.added == [] and db.commits == 1  # no finding: no audit rows, no issue update


def test_checks_rerun_for_a_change_request_whose_project_vanished(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change_request = SimpleNamespace(id=uuid.uuid4(), status="open", project_id=uuid.uuid4())
    queued: list[uuid.UUID] = []
    monkeypatch.setattr(consequences.consequence_tasks, "queue_checks", queued.append)

    def no_gate(*_args: object) -> None:
        raise AssertionError("no project, no ContextGate")

    monkeypatch.setattr(consequences, "ensure_analysis_allowed", no_gate)
    db = _Session({ChangeRequest: change_request})

    response = consequences.rerun_checks(change_request.id, CTX, db)  # type: ignore[arg-type]

    assert response.status_code == 202
    assert queued == [change_request.id]


def test_versions_of_a_vanished_requirement_record_no_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(requirements.change_requests, "versions", lambda _db, _id: [])

    def no_view(*_args: object) -> None:
        raise AssertionError("nothing to record a view of")

    monkeypatch.setattr(requirements.compliance, "record_view", no_view)

    assert requirements.list_versions(ID, CTX, DB) == []  # type: ignore[arg-type]


def test_checks_are_not_rerun_for_a_decided_change_request() -> None:
    from app.core.errors import ConflictError

    merged = SimpleNamespace(id=uuid.uuid4(), status="merged", project_id=uuid.uuid4())
    db = _Session({ChangeRequest: merged})

    with pytest.raises(ConflictError) as refused:
        consequences.rerun_checks(merged.id, CTX, db)  # type: ignore[arg-type]

    assert refused.value.code == "decided"
