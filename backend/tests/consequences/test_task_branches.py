"""Consequence report tasks, white-box (Madhav — US-11, US-34, FR-64, FR-98).

Staleness, marking reports stale after a merge, building a report (decided or gone requests,
markers that never move back, an optional AI narrative that may fail) and the Celery wrapper.
Collaborators are replaced: no database, broker or model.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

from app.classification import narrative
from app.consequences import tasks as consequence_tasks
from app.models import ChangeRequest, ConsequenceReport, Project, Requirement
from app.realtime import bus
from app.realtime.events import CHANGE_REQUEST_CHECKED, Event
from app.services import analysis_orchestrator

pytestmark = pytest.mark.unit


def _report(**overrides: Any) -> Any:
    values = {"base_version": 2, "proposal_revision": 1, "baseline_revision": 3, "is_stale": False}
    return SimpleNamespace(**{**values, **overrides})


def _cr(**overrides: Any) -> Any:
    values = {
        "id": uuid.uuid4(),
        "requirement_id": uuid.uuid4(),
        "project_id": uuid.uuid4(),
        "status": "open",
        "kind": "modify",
        "number": 7,
        "proposal_revision": 1,
        "base_version": 2,
        "checks_proposal_revision": None,
        "checks_base_version": None,
        "updated_at": None,
    }
    return SimpleNamespace(**{**values, **overrides})


class FakeDb:
    def __init__(self, rows: dict[type, Any], current: Any = None, rowcount: int = 0) -> None:
        self.rows = rows
        self.current = current
        self.rowcount = rowcount
        self.added: list[Any] = []
        self.commits = 0
        self.rollbacks = 0
        self.executed: list[Any] = []

    def get(self, model: type, _ident: uuid.UUID) -> Any:
        return self.rows.get(model)

    def add(self, row: Any) -> None:
        row.id = uuid.uuid4()
        self.added.append(row)

    def scalar(self, _query: Any) -> Any:
        return self.current

    def execute(self, statement: Any) -> Any:
        self.executed.append(statement)
        return SimpleNamespace(rowcount=self.rowcount)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


# ── staleness ───────────────────────────────────────────────────────────────────────────────
def test_every_reason_a_report_went_stale_is_named() -> None:
    reasons = consequence_tasks.stale_reasons(
        _report(),
        _cr(proposal_revision=2),
        SimpleNamespace(current_version=3),  # type: ignore[arg-type]
        SimpleNamespace(baseline_revision=4),  # type: ignore[arg-type]
    )

    assert reasons == [
        "the requirement changed since the checks ran",
        "the proposal was edited since the checks ran",
        "the baseline changed since the checks ran",
    ]


def test_a_stale_report_stays_stale_without_a_read() -> None:
    db = FakeDb({})

    assert consequence_tasks.refresh_staleness(db, _report(is_stale=True), _cr()) is True  # type: ignore[arg-type]
    assert db.commits == 0


@pytest.mark.parametrize(("baseline", "stale"), [(3, False), (4, True)])
def test_a_report_is_marked_stale_once_the_baseline_moves(baseline: int, stale: bool) -> None:
    db = FakeDb(
        {
            Requirement: SimpleNamespace(current_version=2),
            Project: SimpleNamespace(baseline_revision=baseline),
        }
    )
    report = _report()

    assert consequence_tasks.refresh_staleness(db, report, _cr()) is stale  # type: ignore[arg-type]
    assert report.is_stale is stale and db.commits == int(stale)


def test_marking_stale_for_an_unknown_project_does_nothing() -> None:
    db = FakeDb({})

    assert consequence_tasks.mark_stale(db, uuid.uuid4()) == 0  # type: ignore[arg-type]
    assert db.executed == [] and db.commits == 0


def test_marking_stale_reports_how_many_rows_changed() -> None:
    db = FakeDb({Project: SimpleNamespace()}, rowcount=3)

    assert consequence_tasks.mark_stale(db, uuid.uuid4()) == 3  # type: ignore[arg-type]
    assert len(db.executed) == 1 and db.commits == 1


# ── building a report ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("change_request", [None, _cr(status="merged")], ids=["gone", "decided"])
def test_no_report_for_a_gone_or_decided_request(change_request: Any) -> None:
    db = FakeDb({ChangeRequest: change_request})

    assert consequence_tasks.build_report(db, uuid.uuid4(), None, None) is None  # type: ignore[arg-type]
    assert db.added == []


@pytest.fixture
def pipeline(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Event]]:
    impact = SimpleNamespace(affected=[SimpleNamespace(as_json=lambda: {"label": "REQ-002"})])
    probe = SimpleNamespace(llm_calls=2)
    check = SimpleNamespace(as_json=lambda: {"key": "stale"})
    monkeypatch.setattr(
        consequence_tasks,
        "ImpactAnalyzer",
        lambda _db: SimpleNamespace(analyse=lambda _r, kind: impact),
    )
    monkeypatch.setattr(consequence_tasks.consequence_checks, "probe", lambda *_a: probe)
    monkeypatch.setattr(
        consequence_tasks.consequence_checks, "run_checks", lambda *_a, open_partners: [check]
    )
    monkeypatch.setattr(consequence_tasks, "open_partners", lambda _db, _r: {})
    monkeypatch.setattr(consequence_tasks, "build_delta", lambda *_a: {"must_rerun": []})
    monkeypatch.setattr(consequence_tasks, "assess", lambda *_a: ("high", ["a reason"]))
    published: list[Event] = []
    monkeypatch.setattr(bus, "publish", published.append)
    yield published


def _db_for(change_request: Any, current: Any) -> FakeDb:
    return FakeDb(
        {
            ChangeRequest: change_request,
            Requirement: SimpleNamespace(id=change_request.requirement_id),
            Project: SimpleNamespace(
                id=change_request.project_id, workspace_id=uuid.uuid4(), baseline_revision=5
            ),
        },
        current=current,
    )


@pytest.mark.parametrize(("marked", "moves"), [(None, True), (1, True), (2, False)])
def test_the_report_is_stored_and_markers_never_move_back(
    pipeline: list[Event], marked: int | None, moves: bool
) -> None:
    change_request = _cr(proposal_revision=1, base_version=2)
    current = _cr(checks_proposal_revision=marked, checks_base_version=9)
    db = _db_for(change_request, current)

    report = consequence_tasks.build_report(db, change_request.id, None, None)  # type: ignore[arg-type]

    assert isinstance(report, ConsequenceReport) and db.added == [report]
    assert (report.proposal_revision, report.base_version, report.baseline_revision) == (1, 2, 5)
    assert (report.risk_level, report.risk_reasons, report.llm_calls) == ("high", ["a reason"], 2)
    assert report.affected == [{"label": "REQ-002"}] and report.checks == [{"key": "stale"}]
    if moves:
        assert (current.checks_proposal_revision, current.checks_base_version) == (1, 2)
        assert current.updated_at is not None
    else:
        assert (current.checks_proposal_revision, current.checks_base_version) == (2, 9)
    (event,) = pipeline
    assert event.type == CHANGE_REQUEST_CHECKED
    assert event.data["report_id"] == str(report.id) and event.data["risk_level"] == "high"


def test_a_request_that_vanished_while_probing_still_gets_its_report(
    pipeline: list[Event],
) -> None:
    change_request = _cr()
    db = _db_for(change_request, current=None)

    report = consequence_tasks.build_report(db, change_request.id, None, None)  # type: ignore[arg-type]

    assert report is not None and db.commits == 1 and len(pipeline) == 1


def test_the_ai_narrative_is_attached_when_a_model_is_configured(
    pipeline: list[Event], monkeypatch: pytest.MonkeyPatch
) -> None:
    change_request, llm = _cr(), object()
    attached: list[tuple[Any, Any, Any]] = []
    monkeypatch.setattr(
        narrative, "attach", lambda _db, report, cr, client: attached.append((report, cr, client))
    )
    db = _db_for(change_request, current=None)

    report = consequence_tasks.build_report(db, change_request.id, llm, None)  # type: ignore[arg-type]

    assert attached == [(report, change_request, llm)] and db.rollbacks == 0


def test_a_failing_narrative_still_publishes_the_checked_event(
    pipeline: list[Event], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    change_request = _cr()

    def broken(*_args: Any) -> None:
        raise RuntimeError("narrative")

    monkeypatch.setattr(narrative, "attach", broken)
    db = _db_for(change_request, current=None)

    with caplog.at_level(logging.ERROR):
        report = consequence_tasks.build_report(db, change_request.id, object(), None)  # type: ignore[arg-type]

    assert report is not None and db.rollbacks == 1
    assert f"Narrative for report {report.id} failed" in caplog.text
    assert len(pipeline) == 1


# ── queueing and the Celery wrapper ─────────────────────────────────────────────────────────
def test_queue_checks_sends_the_build_task(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(analysis_orchestrator, "send", lambda name, args: sent.append((name, args)))
    change_request_id = uuid.uuid4()

    consequence_tasks.queue_checks(change_request_id)

    assert sent == [(consequence_tasks.BUILD, [str(change_request_id)])]


@pytest.mark.parametrize("built", [True, False])
def test_build_report_task_returns_the_report_id(
    monkeypatch: pytest.MonkeyPatch, built: bool
) -> None:
    session, llm, embedder = object(), object(), object()
    report = SimpleNamespace(id=uuid.uuid4()) if built else None

    @contextmanager
    def scope() -> Iterator[object]:
        yield session

    seen: list[tuple[Any, ...]] = []

    def build(*args: Any) -> Any:
        seen.append(args)
        return report

    monkeypatch.setattr(consequence_tasks, "session_scope", scope)
    monkeypatch.setattr(consequence_tasks, "get_llm_client", lambda: llm)
    monkeypatch.setattr(consequence_tasks, "get_embedder", lambda: embedder)
    monkeypatch.setattr(consequence_tasks, "build_report", build)
    change_request_id = uuid.uuid4()

    result = consequence_tasks.build_report_task.run(str(change_request_id))

    assert result == (str(report.id) if report else None)
    assert seen == [(session, change_request_id, llm, embedder)]
