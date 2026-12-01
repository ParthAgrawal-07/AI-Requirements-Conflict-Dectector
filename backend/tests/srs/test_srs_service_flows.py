"""Updated-SRS review, publish and generation edges (Bansil — US-61, FR-106, FR-107, DR-25, NFR-38).

Every refusal of a section review, a regeneration task that finds nothing to do or writes the
template text, fidelity on a published SRS, a publish that fails at its own gate or loses the label
race, comparing across projects, and a draft that cannot start or a section that cannot be written.
"""

import logging
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.classification.srs_sections import SectionUnavailable
from app.core.errors import AppError, BadRequestError, ConflictError, NotFoundError
from app.models import Baseline, Project, User
from app.models.srs import SrsDocument, SrsSection
from app.realtime import bus
from app.realtime.events import SRS_SECTION_READY
from app.services.access import AccessContext, Scope, build_access_context
from app.srs import generator, service


@pytest.fixture(autouse=True)
def quiet_bus(monkeypatch: pytest.MonkeyPatch) -> Iterator[bus.InProcessEventBus]:
    test_bus = bus.InProcessEventBus()
    monkeypatch.setattr(bus, "get_bus", lambda: test_bus)
    yield test_bus


@pytest.fixture
def ctx(db_session: Session, project: Project, user: User) -> AccessContext:
    return build_access_context(db_session, user, Scope(project.workspace_id, project.id))


@pytest.fixture
def make_doc(db_session: Session, project: Project, user: User) -> Callable[..., SrsDocument]:
    def factory(**extra: Any) -> SrsDocument:
        values: dict[str, Any] = {"project_id": project.id, "baseline_revision": 0,
                                  "status": "draft", "created_by": user.id}  # fmt: skip
        if extra.get("status") == "published":
            values["published_at"] = datetime.now(UTC)
        values.update(extra)
        document = SrsDocument(**values)
        db_session.add(document)
        db_session.commit()
        return document

    return factory


def _section(db: Session, document: SrsDocument, key: str, **extra: Any) -> SrsSection:
    values: dict[str, Any] = {"srs_id": document.id, "key": key, "order": 1, "title": key,
                              "kind": "narrative", "body": "Text.", "source": "llm",
                              "status": "pending"}  # fmt: skip
    values.update(extra)
    section = SrsSection(**values)
    db.add(section)
    db.commit()
    return section


# ── labels ──────────────────────────────────────────────────────────────────────────────────
def test_the_next_label_skips_labels_that_are_not_numbers(
    db_session: Session, project: Project, make_doc: Callable[..., SrsDocument]
) -> None:
    make_doc(status="published", version_label="v1.2")
    make_doc(status="published", version_label="final")

    assert service.next_label(db_session, project.id) == "v1.3"


# ── review ──────────────────────────────────────────────────────────────────────────────────
def test_review_refuses_unknown_busy_empty_long_and_non_ai_sections(
    db_session: Session, ctx: AccessContext, make_doc: Callable[..., SrsDocument]
) -> None:
    document = make_doc()
    _section(db_session, document, "1.1_purpose")
    _section(db_session, document, "1.2_scope", status="generating")
    _section(db_session, document, "1.4_references", source="template")
    cases: list[tuple[str, str, dict[str, str], str]] = [
        ("9_none", "accept", {}, "unknown_section"),
        ("1.2_scope", "accept", {}, "generating"),
        ("1.1_purpose", "edit", {"body": "   "}, "empty_section"),
        ("1.1_purpose", "edit", {"body": "x" * (service.MAX_BODY + 1)}, "too_long"),
        ("1.4_references", "regenerate", {}, "not_ai"),
        ("1.1_purpose", "regenerate", {"instruction": "y" * 501}, "too_long"),
    ]

    for key, action, extra, code in cases:
        with pytest.raises((BadRequestError, ConflictError)) as error:
            service.review(db_session, ctx, document, key, action, **extra)
        assert error.value.code == code, key


# ── regenerate (the task) ───────────────────────────────────────────────────────────────────
def test_regenerate_does_nothing_without_a_waiting_section_of_a_draft(
    db_session: Session, make_doc: Callable[..., SrsDocument]
) -> None:
    draft = make_doc()
    _section(db_session, draft, "1.1_purpose", status="pending")
    discarded = make_doc(status="discarded")

    assert service.regenerate(db_session, uuid.uuid4(), "1.1_purpose", None) is None
    assert service.regenerate(db_session, discarded.id, "1.1_purpose", None) is None
    assert service.regenerate(db_session, draft.id, "9_none", None) is None
    assert service.regenerate(db_session, draft.id, "1.1_purpose", None) is None


def test_regenerate_without_a_model_writes_the_template_text(
    db_session: Session,
    make_doc: Callable[..., SrsDocument],
    quiet_bus: bus.InProcessEventBus,
) -> None:
    draft = make_doc()
    _section(db_session, draft, "1.1_purpose", status="generating", body="")

    section = service.regenerate(db_session, draft.id, "1.1_purpose", None)

    assert section is not None
    assert (section.status, section.source) == ("pending", "template")
    assert section.body == "[To be written: the purpose of this specification.]"
    assert section.note == "Template text: no AI model is configured."
    assert [e.type for e in quiet_bus.published] == [SRS_SECTION_READY]


# ── fidelity, discard, publish, compare ─────────────────────────────────────────────────────
def test_fidelity_waits_for_the_draft_and_never_stores_on_a_published_srs(
    db_session: Session, make_doc: Callable[..., SrsDocument]
) -> None:
    with pytest.raises(ConflictError) as error:
        service.run_fidelity(db_session, make_doc(status="generating"))
    assert error.value.code == "generating"

    published = make_doc(status="published", version_label="v1.0")
    report = service.run_fidelity(db_session, published)

    assert report.passed is True
    db_session.refresh(published)
    assert published.fidelity_report is None


def test_a_published_srs_cannot_be_discarded(
    db_session: Session, ctx: AccessContext, make_doc: Callable[..., SrsDocument]
) -> None:
    with pytest.raises(ConflictError) as error:
        service.discard(db_session, ctx, make_doc(status="published", version_label="v1.0"))
    assert error.value.code == "not_a_draft"


def test_publish_lists_pending_sections(
    db_session: Session, ctx: AccessContext, make_doc: Callable[..., SrsDocument]
) -> None:
    document = make_doc()
    _section(db_session, document, "1.1_purpose")
    _section(db_session, document, "1.2_scope", order=2)

    with pytest.raises(AppError) as error:
        service.publish(db_session, ctx, document)

    assert (error.value.code, str(error.value)) == (
        "sections_pending",
        "2 sections still to accept",
    )


def test_publish_rechecks_the_text_and_stores_the_failing_report(
    db_session: Session, ctx: AccessContext, make_doc: Callable[..., SrsDocument]
) -> None:
    item = {"requirement_id": str(uuid.uuid4()), "label": "REQ-1", "body": "Users sign in."}
    document = make_doc(requirements=[item], fidelity_report={"passed": True})
    _section(db_session, document, "1.1_purpose", status="accepted")

    with pytest.raises(AppError) as error:
        service.publish(db_session, ctx, document)

    assert error.value.code == "fidelity_failed"
    db_session.refresh(document)
    assert document.status == "draft"
    assert document.fidelity_report is not None and document.fidelity_report["passed"] is False


def test_a_label_published_at_the_same_moment_is_refused(
    db_session: Session,
    ctx: AccessContext,
    make_doc: Callable[..., SrsDocument],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_doc(status="published", version_label="v1.0")
    document = make_doc(fidelity_report={"passed": True})
    monkeypatch.setattr(service, "next_label", lambda *_a: "v1.0")

    with pytest.raises(ConflictError) as error:
        service.publish(db_session, ctx, document)

    assert error.value.code == "label_taken"
    db_session.refresh(document)
    assert (document.status, document.version_label) == ("draft", None)


@pytest.mark.unit
def test_versions_of_different_projects_are_not_compared() -> None:
    db: Any = None  # never queried
    first = SrsDocument(id=uuid.uuid4(), project_id=uuid.uuid4())
    second = SrsDocument(id=uuid.uuid4(), project_id=uuid.uuid4())

    with pytest.raises(ConflictError) as error:
        service.compare(db, first, second)
    assert error.value.code == "different_projects"


# ── generator ───────────────────────────────────────────────────────────────────────────────
def test_a_draft_needs_a_baseline_of_the_project_with_requirements(
    db_session: Session, ctx: AccessContext, project: Project
) -> None:
    empty = Baseline(project_id=project.id, label="v0", baseline_revision=0, requirement_count=0)
    db_session.add(empty)
    db_session.commit()

    with pytest.raises(NotFoundError):
        generator.create_draft(db_session, ctx, project, baseline_id=uuid.uuid4())
    with pytest.raises(ConflictError) as error:
        generator.create_draft(db_session, ctx, project, baseline_id=empty.id)
    assert error.value.code == "empty_baseline"


def test_generate_skips_a_document_that_is_not_open(
    db_session: Session, make_doc: Callable[..., SrsDocument]
) -> None:
    assert generator.generate(db_session, uuid.uuid4(), None) is None
    assert generator.generate(db_session, make_doc(status="discarded").id, None) is None


def test_a_section_the_model_cannot_write_gets_the_template_text(
    db_session: Session,
    project: Project,
    make_doc: Callable[..., SrsDocument],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = make_doc(status="generating")
    section = _section(db_session, document, "1.1_purpose", status="generating", body="")

    def unavailable(*_a: object, **_k: object) -> None:
        raise SectionUnavailable("1.1_purpose", "budget used up", llm_calls=2)

    monkeypatch.setattr(generator, "write_section", unavailable)

    result = generator.generate(db_session, document.id, llm=object())  # type: ignore[arg-type]

    assert result is not None and result.status == "draft"
    db_session.refresh(section)
    assert (section.source, section.status, section.llm_calls) == ("template", "pending", 2)
    assert section.note == ("Template text: the AI could not write this section (budget used up).")
    assert result.llm_calls == 2


def test_a_section_that_fails_is_logged_and_the_draft_still_finishes(
    db_session: Session,
    make_doc: Callable[..., SrsDocument],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    document = make_doc(status="generating")
    section = _section(db_session, document, "1.1_purpose", status="generating", body="")

    def broken(*_a: object, **_k: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(generator, "write_one", broken)

    with caplog.at_level(logging.ERROR, logger=generator.__name__):
        result = generator.generate(db_session, document.id, None)

    assert result is not None and result.status == "draft"
    db_session.refresh(section)
    assert section.status == "generating"
    assert "section 1.1_purpose failed" in caplog.text


# ── a discard that lands while sections are written (FR-106, #132) ──────────────────────────
def test_write_one_does_nothing_once_the_draft_is_no_longer_open(
    db_session: Session, project: Project, make_doc: Callable[..., SrsDocument]
) -> None:
    document = make_doc(status="discarded")
    section = _section(db_session, document, "1.1_purpose", status="generating", body="")

    written = generator.write_one(
        db_session,
        project,
        document,
        section,
        None,
        None,
        pack="",  # type: ignore[arg-type]
    )

    assert written is False
    db_session.refresh(section)
    assert (section.status, section.body) == ("generating", "")


def test_regenerate_returns_nothing_when_the_draft_closes_before_the_write(
    db_session: Session, make_doc: Callable[..., SrsDocument], monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = make_doc()
    _section(db_session, draft, "1.1_purpose", status="generating", body="")
    monkeypatch.setattr(generator, "write_one", lambda *_a, **_k: False)

    assert service.regenerate(db_session, draft.id, "1.1_purpose", None) is None


def test_generate_stops_without_finishing_when_discarded_during_the_last_section(
    db_session: Session,
    make_doc: Callable[..., SrsDocument],
    monkeypatch: pytest.MonkeyPatch,
    quiet_bus: bus.InProcessEventBus,
) -> None:
    document = make_doc(status="generating")
    _section(db_session, document, "1.1_purpose", status="generating", body="")

    def discarded_elsewhere(db: Session, _p: Any, doc: SrsDocument, *_a: Any, **_k: Any) -> bool:
        # Another request discards the draft; this worker's copy still says "generating"
        # until it re-reads the row under lock at the end.
        db.execute(
            text("UPDATE srs_documents SET status = 'discarded' WHERE id = :id"), {"id": doc.id}
        )
        return True

    monkeypatch.setattr(generator, "write_one", discarded_elsewhere)

    assert generator.generate(db_session, document.id, None) is None
    db_session.refresh(document)
    assert document.status == "discarded"
    assert quiet_bus.published == []
