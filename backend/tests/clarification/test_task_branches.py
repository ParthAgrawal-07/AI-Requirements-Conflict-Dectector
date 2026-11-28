"""Branches of the clarification tasks and generator (Madhav — US-09, US-31, US-36, FR-22, NFR-28).

White-box companions to ``test_generator.py``: the skipped, failed and raced paths of a batch,
a manual request, the thread reply and the Celery wrappers.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clarification import generator
from app.clarification import tasks as clarification_tasks
from app.classification import result_card
from app.classification.budget import CountingBudget
from app.classification.llm_client import (
    FakeTransport,
    LLMClient,
    LLMOutputError,
    LLMRefusedError,
    LLMUnavailableError,
)
from app.core.errors import NotFoundError
from app.models import (
    AnalysisRun,
    Clarification,
    Finding,
    FindingCategory,
    Message,
    MessageKind,
    Project,
    Requirement,
    User,
)
from app.services import messages as message_service
from tests.clarification.test_generator import (  # noqa: F401 - fixtures
    TIMEOUT_QUESTION,
    finding_about,
    pair,
    posted_run,
    reply,
)

Pair = tuple[Requirement, Requirement]
PostedRun = tuple[AnalysisRun, User]


def _run_findings(db: Session, run: AnalysisRun) -> list[Finding]:
    return list(
        db.scalars(
            select(Finding)
            .where(Finding.analysis_run_id == run.id)
            .order_by(Finding.confidence.desc(), Finding.created_at)
        )
    )


def _second_finding(db: Session, run: AnalysisRun) -> Finding:
    first = _run_findings(db, run)[0]
    requirement = clarification_tasks.involved_requirements(db, first)[0]
    extra = finding_about(db, requirement, category=FindingCategory.INCOMPLETE)
    extra.analysis_run_id = run.id
    extra.confidence = 0.05
    db.commit()
    return extra


# ── questions_for_run ───────────────────────────────────────────────────────────────────────
def test_an_unknown_run_gets_no_questions(db_session: Session) -> None:
    assert clarification_tasks.questions_for_run(db_session, uuid.uuid4(), None) == []


def test_an_invalid_finding_is_skipped_and_a_missing_question_is_not_counted(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run, _ = posted_run
    _second_finding(db_session, run)
    seen: list[uuid.UUID] = []

    def question(_db: Session, _llm: Any, finding: Finding) -> Clarification | None:
        seen.append(finding.id)
        if len(seen) == 1:
            raise NotFoundError("Requirement")
        return None

    monkeypatch.setattr(clarification_tasks, "_question", question)
    published: list[AnalysisRun] = []
    monkeypatch.setattr(result_card, "publish_card", lambda _db, r: published.append(r))

    with caplog.at_level(logging.WARNING):
        created = clarification_tasks.questions_for_run(db_session, run.id, None)

    assert created == [] and len(seen) == 2  # the batch went on after the invalid one
    assert "Skipping invalid finding" in caplog.text
    assert published == []  # nothing new, so the card is left alone


def test_a_card_failure_after_a_clean_batch_is_raised(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run, _ = posted_run
    stored = SimpleNamespace(id=uuid.uuid4())
    monkeypatch.setattr(clarification_tasks, "_question", lambda *_a: stored)

    def broken_card(_db: Session, _run: AnalysisRun) -> None:
        raise RuntimeError("card")

    monkeypatch.setattr(result_card, "publish_card", broken_card)

    with pytest.raises(RuntimeError, match="card"):
        clarification_tasks.questions_for_run(db_session, run.id, None)


def test_a_card_failure_during_a_provider_retry_keeps_the_provider_error(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run, _ = posted_run
    _second_finding(db_session, run)
    stored = SimpleNamespace(id=uuid.uuid4())
    calls: list[int] = []

    def question(*_args: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            return stored
        raise LLMUnavailableError("503")

    def broken_card(_db: Session, _run: AnalysisRun) -> None:
        raise RuntimeError("card")

    rollbacks: list[int] = []
    real_rollback = db_session.rollback

    def rollback() -> None:
        rollbacks.append(1)
        real_rollback()

    monkeypatch.setattr(clarification_tasks, "_question", question)
    monkeypatch.setattr(result_card, "publish_card", broken_card)
    monkeypatch.setattr(db_session, "rollback", rollback)

    with caplog.at_level(logging.ERROR), pytest.raises(LLMUnavailableError):
        clarification_tasks.questions_for_run(db_session, run.id, None)

    assert rollbacks == [1]
    assert "Card refresh failed while a provider retry was pending" in caplog.text


# ── question_for_finding and the claimed question ───────────────────────────────────────────
def test_an_unknown_finding_gets_no_question(db_session: Session) -> None:
    assert clarification_tasks.question_for_finding(db_session, uuid.uuid4(), None) is None


def test_without_a_provider_nothing_is_generated_or_published(
    db_session: Session,
    pair: Pair,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = finding_about(db_session, *pair)
    monkeypatch.setattr(clarification_tasks, "get_llm_client", lambda: None)
    monkeypatch.setattr(result_card, "publish_card", lambda *_a: pytest.fail("no card"))

    assert clarification_tasks.question_for_finding(db_session, finding.id, None) is None
    assert db_session.scalar(select(Clarification)) is None


def test_a_question_outside_a_run_publishes_no_card(
    db_session: Session,
    pair: Pair,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = finding_about(db_session, *pair)
    monkeypatch.setattr(result_card, "publish_card", lambda *_a: pytest.fail("no card"))

    result = clarification_tasks.question_for_finding(
        db_session, finding.id, LLMClient(FakeTransport([reply()]))
    )

    assert result is not None and result.question == TIMEOUT_QUESTION
    assert result.message_id is None  # an extracted requirement has no thread


def test_an_exhausted_budget_on_request_returns_nothing(
    db_session: Session,
    pair: Pair,  # noqa: F811
) -> None:
    finding = finding_about(db_session, *pair)
    llm = LLMClient(FakeTransport([reply()]), CountingBudget(0))

    assert clarification_tasks.question_for_finding(db_session, finding.id, llm) is None
    assert db_session.scalar(select(Clarification)) is None


@pytest.mark.parametrize("error", [LLMOutputError("bad json"), LLMRefusedError("refused")])
def test_invalid_or_refused_output_skips_the_finding(
    db_session: Session,
    pair: Pair,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    finding = finding_about(db_session, *pair)

    def generate(*_args: Any) -> None:
        raise error

    monkeypatch.setattr(clarification_tasks, "generate", generate)

    with caplog.at_level(logging.WARNING):
        result = clarification_tasks._question(db_session, LLMClient(FakeTransport([])), finding)

    assert result is None
    assert f"No clarification for finding {finding.id}: {type(error).__name__}" in caplog.text


# ── post_in_thread ──────────────────────────────────────────────────────────────────────────
def _stored_question(db: Session, run: AnalysisRun) -> tuple[Clarification, Finding]:
    finding = _run_findings(db, run)[0]
    clarification = generator.generate(db, LLMClient(FakeTransport([reply()])), finding)
    assert clarification is not None and clarification.message_id is None
    return clarification, finding


def test_a_question_that_no_longer_exists_is_not_posted(
    db_session: Session,
    pair: Pair,  # noqa: F811
) -> None:
    finding = finding_about(db_session, *pair)
    ghost = Clarification(id=uuid.uuid4(), finding_id=finding.id, question="?")

    assert clarification_tasks.post_in_thread(db_session, ghost, finding) is None


def test_an_already_posted_question_returns_its_reply(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
) -> None:
    run, _ = posted_run
    clarification, finding = _stored_question(db_session, run)
    first = clarification_tasks.post_in_thread(db_session, clarification, finding)
    assert first is not None

    again = clarification_tasks.post_in_thread(db_session, clarification, finding)

    assert again is not None and again.id == first.id
    replies = db_session.scalars(select(Message).where(Message.kind == MessageKind.SYSTEM))
    assert len(list(replies)) == 1


def test_a_thread_root_that_is_gone_gets_no_reply(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run, _ = posted_run
    clarification, finding = _stored_question(db_session, run)
    monkeypatch.setattr(
        clarification_tasks,
        "posted_subject",
        lambda _db, _f: SimpleNamespace(origin_message_id=uuid.uuid4()),
    )

    assert clarification_tasks.post_in_thread(db_session, clarification, finding) is None
    assert clarification.message_id is None


def test_a_shared_owner_is_mentioned_once_and_no_project_means_no_announcement(
    db_session: Session,
    posted_run: PostedRun,  # noqa: F811
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run, _ = posted_run
    clarification, finding = _stored_question(db_session, run)
    requirements = clarification_tasks.involved_requirements(db_session, finding)
    assert len(requirements) == 2
    for requirement in requirements:
        requirement.owner_id = user.id
    db_session.commit()
    announced: list[Message] = []
    monkeypatch.setattr(
        message_service, "announce", lambda _e, _p, _c, message: announced.append(message)
    )
    real_get = db_session.get

    def get(model: type, ident: Any, **kwargs: Any) -> Any:
        # Only the lookup after the reply is committed: posting itself needs the project.
        gone = model is Project and clarification.message_id is not None
        return None if gone else real_get(model, ident, **kwargs)

    monkeypatch.setattr(db_session, "get", get)

    message = clarification_tasks.post_in_thread(db_session, clarification, finding)

    assert message is not None and clarification.message_id == message.id
    assert message.body.count(f"<@{user.id}>") == 1
    assert message.mentions == [str(user.id)]
    assert announced == []


# ── Celery wrappers ─────────────────────────────────────────────────────────────────────────
@pytest.fixture
def fake_scope(monkeypatch: pytest.MonkeyPatch) -> object:
    session = object()

    @contextmanager
    def scope() -> Iterator[object]:
        yield session

    monkeypatch.setattr(clarification_tasks, "session_scope", scope)
    return session


def test_generate_for_run_task_counts_the_questions(
    fake_scope: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = uuid.uuid4()
    seen: list[tuple[object, uuid.UUID, object]] = []

    def questions(db: object, rid: uuid.UUID, llm: object) -> list[object]:
        seen.append((db, rid, llm))
        return [object(), object()]

    monkeypatch.setattr(clarification_tasks, "questions_for_run", questions)

    assert clarification_tasks.generate_for_run_task.run(str(run_id)) == 2
    assert seen == [(fake_scope, run_id, None)]


@pytest.mark.parametrize("found", [True, False])
def test_generate_for_finding_task_returns_the_question_id(
    fake_scope: object, monkeypatch: pytest.MonkeyPatch, found: bool
) -> None:
    finding_id = uuid.uuid4()
    question = SimpleNamespace(id=uuid.uuid4()) if found else None
    seen: list[tuple[object, uuid.UUID, object]] = []

    def make(db: object, fid: uuid.UUID, llm: object) -> Any:
        seen.append((db, fid, llm))
        return question

    monkeypatch.setattr(clarification_tasks, "question_for_finding", make)

    result = clarification_tasks.generate_for_finding_task.run(str(finding_id))

    assert result == (str(question.id) if question else None)
    assert seen == [(fake_scope, finding_id, None)]


# ── generator edges ─────────────────────────────────────────────────────────────────────────
def test_a_finding_without_requirements_gets_no_question(
    db_session: Session,
    pair: Pair,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = finding_about(db_session, *pair)
    monkeypatch.setattr(generator, "involved_requirements", lambda _db, _f: [])
    transport = FakeTransport([])

    assert generator.generate(db_session, LLMClient(transport), finding) is None
    assert transport.calls == []


def test_a_question_stored_concurrently_is_reused(
    db_session: Session,
    pair: Pair,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = finding_about(db_session, *pair)
    real_ask = generator.ask
    winner = Clarification(finding_id=finding.id, question="Stored by the other delivery?")

    def racing_ask(*args: Any, **kwargs: Any) -> Any:
        output = real_ask(*args, **kwargs)
        db_session.add(winner)  # another delivery commits first
        db_session.flush()
        return output

    monkeypatch.setattr(generator, "ask", racing_ask)

    result = generator.generate(db_session, LLMClient(FakeTransport([reply()])), finding)

    assert result is not None and result.id == winner.id
    rows = list(db_session.scalars(select(Clarification)))
    assert [r.question for r in rows] == ["Stored by the other delivery?"]


def test_with_no_attempts_left_the_ask_gives_up_without_a_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(generator, "MAX_GENERIC_RETRIES", -1)
    transport = FakeTransport([])

    assert generator.ask(LLMClient(transport), "system", "user", ["REQ-1"], []) is None
    assert transport.calls == []


def test_missing_information_is_listed_as_escaped_data() -> None:
    _system, user = generator.render_messages(
        FindingCategory.INCOMPLETE,
        "Incomplete.",
        [("REQ-1", "The system shall respond.")],
        missing=["the time <limit>", "the unit"],
    )

    assert "Missing information: the time &lt;limit&gt;; the unit\n" in user
