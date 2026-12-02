"""White-box tests of the Celery task wrappers in ``app.core.tasks`` (US-05, US-25, US-31, NFR-28, G1).

Each wrapper opens a session, calls one service and returns a JSON-friendly value. The services
have their own tests; here they are replaced so every branch of the wrapper runs without a worker,
a model or an LLM.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from celery.exceptions import Retry

from app.classification import budget as budget_module
from app.classification import llm_client as llm_module
from app.classification import tasks as classification_tasks
from app.classification.budget import BudgetExceededError
from app.classification.llm_client import LLMUnavailableError
from app.core import tasks
from app.core.errors import ConflictError
from app.embeddings import model as model_module
from app.embeddings import store as store_module
from app.models import ClassificationStatus
from app.services import analysis_orchestrator as orchestrator
from app.services import join_codes as join_codes_module

pytestmark = pytest.mark.unit

RUN = str(uuid.uuid4())
PAIR = str(uuid.uuid4())
REQ = str(uuid.uuid4())


class FakeSession:
    def __init__(self, pair: Any = None) -> None:
        self.pair = pair
        self.rollbacks = 0
        self.commits = 0

    def rollback(self) -> None:
        self.rollbacks += 1

    def commit(self) -> None:
        self.commits += 1

    def get(self, _model: type, _id: uuid.UUID, **_options: Any) -> Any:
        return self.pair


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeSession:
    session = FakeSession()

    @contextmanager
    def scope() -> Iterator[FakeSession]:
        yield session

    monkeypatch.setattr(tasks, "session_scope", scope)
    return session


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str, str]]:
    calls: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(orchestrator, "work_pending", lambda _db, _run, _kind, _subject: True)
    monkeypatch.setattr(
        orchestrator,
        "record",
        lambda _db, run_id, kind, subject, outcome: calls.append(
            (str(run_id), kind, str(subject), outcome)
        ),
    )
    monkeypatch.setattr(orchestrator, "pair_outcome", lambda _db, _id: "done")
    monkeypatch.setattr(orchestrator, "check_outcome", lambda _db, _id: "done")
    return calls


def _llm(monkeypatch: pytest.MonkeyPatch, configured: bool) -> None:
    monkeypatch.setattr(llm_module, "get_llm_client", lambda: object() if configured else None)


def _raise(exc: BaseException) -> Any:
    def fn(*_args: Any, **_kwargs: Any) -> None:
        raise exc

    return fn


def test_ping() -> None:
    assert tasks.ping.run() == "pong"


class TestDispatchAnalysis:
    def test_a_broker_failure_is_logged_not_raised(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        monkeypatch.setattr(tasks.celery_app, "send_task", _raise(ConnectionError("down")))
        tasks.dispatch_analysis("doc-1")
        assert "Could not queue analysis of document doc-1" in caplog.text


def test_expire_join_codes(db: FakeSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(join_codes_module, "expire_stale", lambda _db: (2, 3))
    assert tasks.expire_join_codes_task.run() == [2, 3]


class TestRunDocument:
    @pytest.mark.parametrize(("run", "expected"), [(SimpleNamespace(id="r1"), "r1"), (None, None)])
    def test_embeds_then_starts_a_run(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, run: Any, expected: str | None
    ) -> None:
        embedded: list[uuid.UUID] = []
        seen: dict[str, Any] = {}
        _llm(monkeypatch, configured=False)
        monkeypatch.setattr(model_module, "get_embedder", lambda: "embedder")
        monkeypatch.setattr(
            store_module, "embed_document", lambda _db, doc_id, _e: embedded.append(doc_id)
        )

        def start(_db: Any, doc_id: uuid.UUID, *, llm_configured: bool) -> Any:
            seen["llm"] = llm_configured
            return run

        monkeypatch.setattr(orchestrator, "start_document_run", start)
        doc = str(uuid.uuid4())
        assert tasks.run_document_task.run(doc) == expected
        assert embedded == [uuid.UUID(doc)]
        assert seen["llm"] is False


class TestRunRequirement:
    @pytest.mark.parametrize(("run", "expected"), [(SimpleNamespace(id="r2"), "r2"), (None, None)])
    def test_starts_the_run(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, run: Any, expected: str | None
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(model_module, "get_embedder", lambda: "embedder")
        seen: dict[str, Any] = {}

        def start(_db: Any, run_id: uuid.UUID, *, llm_configured: bool, embedder: Any) -> Any:
            seen.update(run_id=run_id, llm=llm_configured, embedder=embedder)
            return run

        monkeypatch.setattr(orchestrator, "start_requirement_run", start)
        assert tasks.run_requirement_task.run(RUN) == expected
        assert seen == {"run_id": uuid.UUID(RUN), "llm": True, "embedder": "embedder"}


def test_after_run(db: FakeSession, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[uuid.UUID, str]] = []
    monkeypatch.setattr(orchestrator, "after_run", lambda _db, run_id, t: calls.append((run_id, t)))
    tasks.after_run_task.run(RUN, "parked")
    assert calls == [(uuid.UUID(RUN), "parked")]


def test_resume_waiting(db: FakeSession, monkeypatch: pytest.MonkeyPatch) -> None:
    resumed = [uuid.uuid4(), uuid.uuid4()]
    _llm(monkeypatch, configured=True)
    monkeypatch.setattr(budget_module, "get_budget_guard", lambda: "guard")
    monkeypatch.setattr(
        orchestrator,
        "resume_waiting",
        lambda _db, *, budget, llm_configured: (
            resumed if budget == "guard" and llm_configured else []
        ),
    )
    assert tasks.resume_waiting_task.run() == [str(r) for r in resumed]


@pytest.mark.parametrize(("retries", "seconds"), [(0, 10), (1, 20), (4, 160), (5, 300), (9, 300)])
def test_backoff_doubles_up_to_five_minutes(retries: int, seconds: int) -> None:
    assert tasks._backoff(retries) == seconds


def _capture_retry(monkeypatch: pytest.MonkeyPatch, task: Any) -> list[int]:
    """Called directly, Celery's ``retry`` re-raises the error; record the countdown instead."""
    countdowns: list[int] = []

    def retry(*, exc: BaseException, countdown: int) -> Retry:
        countdowns.append(countdown)
        return Retry(exc=exc)

    monkeypatch.setattr(task, "retry", retry)
    return countdowns


def _with_retries(task: Any, retries: int) -> Any:
    task.push_request(retries=retries)
    return task


class TestClassifyPair:
    def test_classifies_and_records(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        called: list[uuid.UUID] = []
        monkeypatch.setattr(
            classification_tasks,
            "classify_candidate_pair",
            lambda _db, pid, _llm, run_id: called.append(pid),
        )
        assert tasks.classify_pair_in_run_task.run(RUN, PAIR) == "done"
        assert called == [uuid.UUID(PAIR)]
        assert recorded == [(RUN, "pair", PAIR, "done")]

    def test_without_an_llm_the_pair_is_only_counted(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=False)
        monkeypatch.setattr(
            classification_tasks, "classify_candidate_pair", _raise(AssertionError())
        )
        assert tasks.classify_pair_in_run_task.run(RUN, PAIR) == "done"

    def test_an_unavailable_provider_is_retried_with_backoff(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_candidate_pair", _raise(LLMUnavailableError("429"))
        )
        countdowns = _capture_retry(monkeypatch, tasks.classify_pair_in_run_task)
        task = _with_retries(tasks.classify_pair_in_run_task, 2)
        try:
            with pytest.raises(Retry):
                task.run(RUN, PAIR)
        finally:
            task.pop_request()
        assert countdowns == [40]
        assert recorded == []

    @pytest.mark.parametrize("pair_exists", [True, False])
    def test_after_the_last_retry_the_pair_is_marked_failed_never_dropped(
        self,
        db: FakeSession,
        monkeypatch: pytest.MonkeyPatch,
        recorded: list[Any],
        pair_exists: bool,
    ) -> None:
        pair = (
            SimpleNamespace(classification_status=ClassificationStatus.PENDING, last_error=None)
            if pair_exists
            else None
        )
        db.pair = pair
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_candidate_pair", _raise(LLMUnavailableError("5xx"))
        )
        task = _with_retries(tasks.classify_pair_in_run_task, 5)
        try:
            assert task.run(RUN, PAIR) == "done"
        finally:
            task.pop_request()
        assert db.rollbacks == 1
        if pair is not None:
            assert pair.classification_status == ClassificationStatus.FAILED
            assert pair.last_error == "provider_unavailable"
            assert db.commits == 1
        else:
            assert db.commits == 0
        assert recorded == [(RUN, "pair", PAIR, "done")]

    @pytest.mark.parametrize("error", [BudgetExceededError(None), ConflictError("setup")])
    def test_budget_and_app_errors_roll_back_and_still_count(
        self,
        db: FakeSession,
        monkeypatch: pytest.MonkeyPatch,
        recorded: list[Any],
        error: Exception,
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(classification_tasks, "classify_candidate_pair", _raise(error))
        assert tasks.classify_pair_in_run_task.run(RUN, PAIR) == "done"
        assert db.rollbacks == 1
        assert recorded == [(RUN, "pair", PAIR, "done")]


class TestCheckRequirement:
    def test_checks_and_records(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        called: list[uuid.UUID] = []
        monkeypatch.setattr(
            classification_tasks,
            "classify_requirement",
            lambda _db, rid, _llm, run_id: called.append(rid),
        )
        assert tasks.check_requirement_in_run_task.run(RUN, REQ) == "done"
        assert called == [uuid.UUID(REQ)]
        assert recorded == [(RUN, "check", REQ, "done")]

    def test_without_an_llm_the_requirement_is_only_counted(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=False)
        assert tasks.check_requirement_in_run_task.run(RUN, REQ) == "done"

    def test_an_unavailable_provider_is_retried_with_backoff(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_requirement", _raise(LLMUnavailableError("x"))
        )
        countdowns = _capture_retry(monkeypatch, tasks.check_requirement_in_run_task)
        task = _with_retries(tasks.check_requirement_in_run_task, 0)
        try:
            with pytest.raises(Retry):
                task.run(RUN, REQ)
        finally:
            task.pop_request()
        assert countdowns == [10]

    def test_after_the_last_retry_it_is_counted(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_requirement", _raise(LLMUnavailableError("x"))
        )
        task = _with_retries(tasks.check_requirement_in_run_task, 5)
        try:
            assert task.run(RUN, REQ) == "done"
        finally:
            task.pop_request()
        assert db.rollbacks == 1

    def test_an_exhausted_budget_is_recorded_as_budget(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_requirement", _raise(BudgetExceededError(None))
        )
        assert tasks.check_requirement_in_run_task.run(RUN, REQ) == "budget"
        assert recorded == [(RUN, "check", REQ, "budget")]

    def test_an_app_error_rolls_back(
        self, db: FakeSession, monkeypatch: pytest.MonkeyPatch, recorded: list[Any]
    ) -> None:
        _llm(monkeypatch, configured=True)
        monkeypatch.setattr(
            classification_tasks, "classify_requirement", _raise(ConflictError("setup"))
        )
        assert tasks.check_requirement_in_run_task.run(RUN, REQ) == "done"
        assert db.rollbacks == 1
