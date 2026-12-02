"""Analysis orchestration edge paths (Parth — US-05 enabler, US-31, G1): the real task sender,
duplicate or orphaned deliveries, already-closed runs and best-effort follow-ups."""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    Document,
    DocumentFormat,
    DocumentStatus,
    Project,
    Requirement,
    User,
)
from app.realtime import bus
from app.services import analysis_orchestrator as orchestrator

# Bound at import time, before the autouse ``followups`` fixture replaces it with a recorder.
REAL_SEND = orchestrator.send

Sent = list[tuple[str, list[str]]]


def _run(
    db: Session,
    project: Project,
    *,
    scope: AnalysisScope = AnalysisScope.REQUIREMENT,
    subject_id: uuid.UUID | None = None,
    status: AnalysisRunStatus = AnalysisRunStatus.RUNNING,
    **values: object,
) -> AnalysisRun:
    run = AnalysisRun(
        project_id=project.id,
        scope=scope,
        subject_id=subject_id or uuid.uuid4(),
        status=status,
        **values,
    )
    db.add(run)
    db.commit()
    return run


@pytest.mark.unit
def test_send_queues_by_name_without_retrying(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, list[str], bool]] = []

    def send_task(name: str, args: list[str], retry: bool) -> None:
        calls.append((name, args, retry))

    monkeypatch.setattr(orchestrator.celery_app, "send_task", send_task)

    REAL_SEND("analysis.after_run", ["r"])

    assert calls == [("analysis.after_run", ["r"], False)]


@pytest.mark.unit
def test_a_broker_outage_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def send_task(name: str, args: list[str], retry: bool) -> None:
        raise ConnectionError("broker down")

    monkeypatch.setattr(orchestrator.celery_app, "send_task", send_task)
    with caplog.at_level(logging.WARNING, logger=orchestrator.__name__):
        REAL_SEND("analysis.after_run", ["r"])

    assert "Could not queue analysis.after_run" in caplog.text


def test_a_requirement_run_whose_requirement_is_gone_does_nothing(
    db_session: Session, project: Project
) -> None:
    run = _run(db_session, project, status=AnalysisRunStatus.QUEUED)
    dispatched: Sent = []

    started = orchestrator.start_requirement_run(
        db_session,
        run.id,
        llm_configured=True,
        embedder=object(),  # type: ignore[arg-type]
        dispatch=lambda name, args: dispatched.append((name, args)),
    )

    assert started is None and dispatched == []
    db_session.refresh(run)
    assert run.status is AnalysisRunStatus.QUEUED


def test_a_document_that_is_not_processed_is_not_analysed(
    db_session: Session, project: Project, user: User
) -> None:
    document = Document(
        workspace_id=project.workspace_id,
        project_id=project.id,
        uploaded_by=user.id,
        filename="srs.docx",
        format=DocumentFormat.DOCX,
        size_bytes=1,
        sha256="2" * 64,
        storage_path="srs.docx",
        status=DocumentStatus.PROCESSING,
    )
    db_session.add(document)
    db_session.commit()

    assert orchestrator.start_document_run(db_session, document.id, llm_configured=True) is None
    assert orchestrator.start_document_run(db_session, uuid.uuid4(), llm_configured=True) is None


def test_an_unchecked_requirement_counts_as_a_failed_check(
    db_session: Session, make_requirement: Callable[..., Requirement]
) -> None:
    unchecked = make_requirement(single_checked_version=None)
    checked = make_requirement("The system shall export CSV.", single_checked_version=1)

    assert orchestrator.check_outcome(db_session, unchecked.id) == "failed"
    assert orchestrator.check_outcome(db_session, checked.id) == "done"
    assert orchestrator.check_outcome(db_session, uuid.uuid4()) == "done"


def test_counting_on_a_missing_run_is_a_no_op(db_session: Session, followups: Sent) -> None:
    orchestrator.record(db_session, uuid.uuid4(), "pair", uuid.uuid4(), "done")

    assert followups == []


def test_counting_on_a_queued_run_is_a_no_op(
    db_session: Session, project: Project, followups: Sent
) -> None:
    run = _run(db_session, project, status=AnalysisRunStatus.QUEUED, pairs_total=1)

    orchestrator.record(db_session, run.id, "pair", uuid.uuid4(), "done")

    db_session.refresh(run)
    assert run.status is AnalysisRunStatus.QUEUED and run.pairs_done == 0
    assert run.finished_at is None and followups == []


def test_closing_a_closed_run_announces_nothing(
    db_session: Session, project: Project, followups: Sent
) -> None:
    finished = datetime(2026, 1, 1, tzinfo=UTC)
    run = _run(db_session, project, status=AnalysisRunStatus.DONE, finished_at=finished)

    orchestrator._close(db_session, run)

    db_session.refresh(run)
    assert run.finished_at == finished and followups == []


def test_after_run_of_a_missing_run_does_nothing(db_session: Session, followups: Sent) -> None:
    orchestrator.after_run(db_session, uuid.uuid4())

    assert followups == []


def test_failed_follow_ups_are_logged_and_never_reopen_the_run(
    db_session: Session,
    project: Project,
    followups: Sent,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from app.classification import llm_client, result_card
    from app.graph import deltas
    from app.search import rule_checker
    from app.services import issues
    from app.suggestions import tasks as suggestion_tasks

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("follow-up failed")

    class BrokenOpener:
        def __init__(self, db: Session) -> None:
            self.db = db

        def on_run(self, run: AnalysisRun) -> None:
            boom()

    monkeypatch.setattr(llm_client, "get_llm_client", lambda: None)
    monkeypatch.setattr(rule_checker, "on_run", boom)
    monkeypatch.setattr(issues, "ConflictIssueOpener", BrokenOpener)
    monkeypatch.setattr(deltas, "run_finished", boom)
    monkeypatch.setattr(suggestion_tasks, "for_run", boom)
    monkeypatch.setattr(result_card, "publish_card", boom)
    run = _run(
        db_session,
        project,
        status=AnalysisRunStatus.DONE,
        error_message=orchestrator.NO_LLM,
        finished_at=datetime.now(UTC),
    )

    with caplog.at_level(logging.ERROR, logger=orchestrator.__name__):
        orchestrator.after_run(db_session, run.id, orchestrator.CLOSED)

    for step in ("Rule checks", "Auto conflict issues", "Map delta", "Suggestions", "Result card"):
        assert step in caplog.text
    # A run that ended with an error gets no clarification questions.
    assert [name for name, _ in followups if name == orchestrator.CLARIFY_RUN] == []
    db_session.refresh(run)
    assert run.status is AnalysisRunStatus.DONE


def test_a_late_follow_up_of_a_running_run_publishes_no_card(
    db_session: Session, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.classification import result_card

    cards: list[uuid.UUID] = []
    monkeypatch.setattr(result_card, "publish_card", lambda db, run: cards.append(run.id))
    run = _run(db_session, project, status=AnalysisRunStatus.RUNNING)

    orchestrator.after_run(db_session, run.id, orchestrator.PARKED)

    assert cards == []


class _Budget:
    def remaining(self, project_id: uuid.UUID) -> int | None:
        return None


def test_a_run_someone_else_resumed_is_not_reported(
    db_session: Session, project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(db_session, project, status=AnalysisRunStatus.WAITING_BUDGET)
    monkeypatch.setattr(orchestrator, "resume_run", lambda *args, **kwargs: False)

    resumed = orchestrator.resume_waiting(
        db_session,
        budget=_Budget(),  # type: ignore[arg-type]
        llm_configured=True,
    )

    assert resumed == []


def test_a_parked_document_run_resumes_over_its_documents_requirements(
    db_session: Session,
    project: Project,
    make_requirement: Callable[..., Requirement],
) -> None:
    requirement = make_requirement(single_checked_version=None)
    run = _run(
        db_session,
        project,
        scope=AnalysisScope.DOCUMENT,
        subject_id=requirement.document_id,
        status=AnalysisRunStatus.WAITING_BUDGET,
    )
    dispatched: Sent = []

    resumed = orchestrator.resume_run(
        db_session,
        run.id,
        llm_configured=True,
        dispatch=lambda name, args: dispatched.append((name, args)),
    )

    assert resumed
    assert dispatched == [(orchestrator.CHECK_REQUIREMENT, [str(run.id), str(requirement.id)])]
    db_session.refresh(run)
    assert run.status is AnalysisRunStatus.RUNNING and run.checks_total == 1


def test_an_event_for_a_deleted_project_is_not_published(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    published: list[object] = []
    monkeypatch.setattr(bus, "publish", published.append)
    row = SimpleNamespace(project_id=uuid.uuid4())

    orchestrator._publish(db_session, row)  # type: ignore[arg-type]

    assert published == []
