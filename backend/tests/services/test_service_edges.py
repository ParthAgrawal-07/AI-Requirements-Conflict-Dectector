"""Edge paths of the small services: duplicate users, best-effort deletes, the session store
dependency, project updates, the upload hand-off and processing failures (Parth — US-02, US-03,
US-27, NFR-08)."""

import io
import logging
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.ingestion import Requirement as Extracted
from app.ingestion import SegmentationResult
from app.models import Document, DocumentStatus, Project, User
from app.services import documents, processing, sessions
from app.services.processing import ProcessingOutcome, Stage, process_document
from app.services.projects import update_project
from app.services.storage import LocalFileStorage
from app.services.users import create_user
from tests.factories import make_docx


def test_a_second_user_with_the_same_email_is_a_conflict(db_session: Session, user: User) -> None:
    with pytest.raises(ConflictError):
        create_user(
            db_session,
            email=user.email.upper(),
            password="another-long-password-123",
            full_name="Twin",
        )


@pytest.mark.unit
def test_a_failed_delete_is_logged_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    storage = LocalFileStorage(tmp_path)
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "f.pdf").write_bytes(b"x")

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "unlink", refuse)
    with caplog.at_level(logging.WARNING, logger="app.services.storage"):
        storage.delete("a/f.pdf")

    assert "Could not delete stored file a/f.pdf" in caplog.text
    assert (tmp_path / "a" / "f.pdf").exists()


@pytest.mark.unit
def test_the_session_store_dependency_is_redis_backed_and_cached() -> None:
    sessions.get_session_store.cache_clear()
    try:
        store = sessions.get_session_store()
        assert isinstance(store, sessions.RedisSessionStore)
        assert sessions.get_session_store() is store
    finally:
        sessions.get_session_store.cache_clear()


def test_updating_an_unknown_project_field_is_a_route_bug(
    db_session: Session, project: Project, user: User
) -> None:
    with pytest.raises(ValueError, match="Not updatable"):
        update_project(db_session, project=project, actor=user, changes={"workspace_id": None})


@pytest.mark.unit
def test_dispatch_queues_the_extraction_task(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import tasks

    queued: list[str] = []

    class Result:
        id = "task-42"

    def delay(document_id: str) -> Result:
        queued.append(document_id)
        return Result()

    monkeypatch.setattr(tasks.process_document_task, "delay", delay)
    document_id = uuid.uuid4()

    assert documents.dispatch_processing(document_id) == "task-42"
    assert queued == [str(document_id)]


def test_an_upload_that_fails_before_it_has_a_key_stores_nothing(
    db_session: Session,
    project: Project,
    user: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = LocalFileStorage(tmp_path / "uploads")
    deleted: list[str] = []
    monkeypatch.setattr(storage, "delete", deleted.append)

    def broken_flush(*args: object, **kwargs: object) -> None:
        raise RuntimeError("database went away")

    monkeypatch.setattr(db_session, "flush", broken_flush)

    with pytest.raises(RuntimeError, match="went away"):
        documents.create_document_from_upload(
            db_session,
            user=user,
            project=project,
            filename="srs.docx",
            source=io.BytesIO(make_docx("REQ-1: The system shall log in.")),
            storage=storage,
            max_upload_size_mb=5,
        )

    monkeypatch.undo()
    assert deleted == []
    assert [p for p in (tmp_path / "uploads").rglob("*") if p.is_file()] == []
    count = db_session.scalar(
        select(func.count()).select_from(Document).where(Document.project_id == project.id)
    )
    assert count == 0


def test_a_failure_while_saving_requirements_fails_the_document_at_persistence(
    db_session: Session,
    storage: LocalFileStorage,
    make_stored_document: Callable[..., Document],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = make_stored_document(make_docx("REQ-1: x"))
    item = Extracted(id="REQ-1", raw_text="REQ-1: x", source_document="s", location="p 1")

    def broken_row(*args: object) -> None:
        raise RuntimeError("bad row")

    monkeypatch.setattr(processing, "_to_row", broken_row)

    outcome = process_document(
        db_session,
        document.id,
        storage=storage,
        extract=lambda path: SegmentationResult(requirements=[item]),
    )

    assert outcome is ProcessingOutcome.FAILED
    db_session.refresh(document)
    assert document.status is DocumentStatus.FAILED
    assert document.error_message is not None
    assert document.error_message.startswith("[persistence]")
    assert "bad row" not in document.error_message


def test_failing_a_document_that_is_gone_still_reports_failure(db_session: Session) -> None:
    outcome = processing._fail(db_session, uuid.uuid4(), Stage.EXTRACTION, "unreadable")

    assert outcome is ProcessingOutcome.FAILED
