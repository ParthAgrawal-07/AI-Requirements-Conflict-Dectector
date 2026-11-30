"""Classification task edges (Keval — US-05, US-07; G1): missing rows, findings stored before G1,
refusals, a duplicate delivery of the same task, and the Celery wrappers."""

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.classification import tasks
from app.classification.budget import BudgetExceededError
from app.classification.llm_client import (
    FakeTransport,
    LLMClient,
    LLMOutputError,
    LLMRefusedError,
    LLMUnavailableError,
)
from app.classification.tasks import classify_candidate_pair, classify_requirement
from app.core.errors import ConflictError
from app.models import (
    CandidatePair,
    ClassificationStatus,
    Finding,
    Project,
    Requirement,
    RequirementState,
)


def _pair_reply(category: str = "Conflicting") -> str:
    return json.dumps(
        {
            "category": category,
            "confidence": 0.9,
            "rationale": "REQ-1 and REQ-2 give different timeouts.",
            "dependency_direction": None,
            "evidence": [],
        }
    )


def _single_reply(category: str = "Ambiguous") -> str:
    return json.dumps(
        {
            "category": category,
            "confidence": 0.8,
            "rationale": "REQ-1 says fast without a number.",
            "vague_terms": ["fast"],
            "missing_information": [],
        }
    )


class _RefusingTransport:
    label = "fake/refusing"

    def __init__(self) -> None:
        self.calls = 0

    def send(self, system: str, user: str) -> str:
        self.calls += 1
        raise LLMRefusedError("declined")


class _FakeSession:
    """Answers ``scalar`` from a queue and ``get`` by model, for rows a real FK cannot lose."""

    def __init__(self, scalars: list[Any], rows: dict[type, Any]) -> None:
        self._scalars = scalars
        self._rows = rows

    def scalar(self, _statement: object) -> Any:
        return self._scalars.pop(0)

    def get(self, model: type, _id: uuid.UUID) -> Any:
        return self._rows.get(model)


@pytest.fixture
def pair(db_session: Session, make_requirement: Callable[..., Requirement]) -> CandidatePair:
    a = make_requirement("Sessions end after 30 minutes.", source_req_id="REQ-1")
    b = make_requirement("Sessions end after 5 minutes.", source_req_id="REQ-2")
    low, high = CandidatePair.ordered(a.id, b.id)
    candidate = CandidatePair(requirement_a_id=low, requirement_b_id=high, similarity_score=0.9)
    db_session.add(candidate)
    db_session.commit()
    return candidate


class TestPairEdges:
    def test_an_unknown_pair_is_skipped(self, db_session: Session) -> None:
        transport = FakeTransport([])
        assert classify_candidate_pair(db_session, uuid.uuid4(), LLMClient(transport)) is None
        assert transport.calls == []

    def test_a_pair_whose_requirement_is_gone_is_skipped(self) -> None:
        pair = SimpleNamespace(requirement_a_id=uuid.uuid4(), requirement_b_id=uuid.uuid4())
        db = _FakeSession([pair], {})
        transport = FakeTransport([])

        result = classify_candidate_pair(db, uuid.uuid4(), LLMClient(transport))  # type: ignore[arg-type]

        assert result is None and transport.calls == []

    def test_a_pair_whose_project_is_gone_is_skipped(self) -> None:
        pair = SimpleNamespace(
            id=uuid.uuid4(),
            requirement_a_id=uuid.uuid4(),
            requirement_b_id=uuid.uuid4(),
            classification_status=ClassificationStatus.PENDING,
        )
        requirement = SimpleNamespace(project_id=uuid.uuid4(), current_version=1)
        db = _FakeSession([pair, None], {Requirement: requirement})
        transport = FakeTransport([])

        result = classify_candidate_pair(db, pair.id, LLMClient(transport))  # type: ignore[arg-type]

        assert result is None and transport.calls == []

    def test_a_finding_stored_before_g1_marks_the_pair_done(
        self, db_session: Session, pair: CandidatePair
    ) -> None:
        assert classify_candidate_pair(
            db_session, pair.id, LLMClient(FakeTransport([_pair_reply()]))
        )
        pair.classification_status = ClassificationStatus.PENDING
        pair.a_version = pair.b_version = None
        attempts = pair.attempts
        db_session.commit()
        again = FakeTransport([_pair_reply()])

        assert classify_candidate_pair(db_session, pair.id, LLMClient(again)) is None

        db_session.refresh(pair)
        assert again.calls == []
        assert pair.classification_status is ClassificationStatus.DONE
        assert (pair.a_version, pair.b_version) == (1, 1)
        assert pair.attempts == attempts + 1

    def test_a_refusal_fails_the_pair_with_a_reason(
        self, db_session: Session, pair: CandidatePair
    ) -> None:
        transport = _RefusingTransport()

        assert classify_candidate_pair(db_session, pair.id, LLMClient(transport)) is None

        db_session.refresh(pair)
        assert transport.calls == 1  # a refusal is not re-asked
        assert pair.classification_status is ClassificationStatus.FAILED
        assert pair.last_error == "refused"
        assert db_session.scalars(select(Finding)).all() == []

    def test_a_second_delivery_that_loses_the_insert_race_returns_none(
        self, db_session: Session, pair: CandidatePair, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        first = classify_candidate_pair(
            db_session, pair.id, LLMClient(FakeTransport([_pair_reply()]))
        )
        assert first is not None
        # The other delivery's finding is not visible yet when this one checks.
        pair.classification_status = ClassificationStatus.PENDING
        db_session.commit()
        monkeypatch.setattr(tasks, "_live_pair_finding", lambda _db, _id: None)

        second = classify_candidate_pair(
            db_session, pair.id, LLMClient(FakeTransport([_pair_reply("Duplicate")]))
        )

        assert second is None
        db_session.refresh(pair)
        assert pair.classification_status is ClassificationStatus.DONE
        assert [f.id for f in db_session.scalars(select(Finding))] == [first.id]


class TestRequirementEdges:
    def test_unknown_and_rejected_requirements_are_skipped(
        self, db_session: Session, make_requirement: Callable[..., Requirement]
    ) -> None:
        rejected = make_requirement("It shall be fast.", state=RequirementState.REJECTED)
        transport = FakeTransport([])
        llm = LLMClient(transport)

        assert classify_requirement(db_session, uuid.uuid4(), llm) is None
        assert classify_requirement(db_session, rejected.id, llm) is None
        assert transport.calls == []

    def test_a_requirement_whose_project_is_gone_is_skipped(self) -> None:
        requirement = SimpleNamespace(
            state=RequirementState.PROPOSED,
            single_checked_version=None,
            current_version=1,
            project_id=uuid.uuid4(),
        )
        db = _FakeSession([requirement], {})
        transport = FakeTransport([])

        result = classify_requirement(db, uuid.uuid4(), LLMClient(transport))  # type: ignore[arg-type]

        assert result is None and transport.calls == []

    @pytest.mark.parametrize(
        "transport",
        [_RefusingTransport(), FakeTransport(["not json"] * 4)],
        ids=["refused", "invalid-output"],
    )
    def test_a_refused_or_invalid_check_stays_due_for_the_next_run(
        self,
        db_session: Session,
        make_requirement: Callable[..., Requirement],
        transport: Any,
    ) -> None:
        requirement = make_requirement("The app shall be fast.", source_req_id="REQ-1")

        assert classify_requirement(db_session, requirement.id, LLMClient(transport)) is None

        db_session.refresh(requirement)
        assert requirement.single_checked_version is None
        assert db_session.scalars(select(Finding)).all() == []

    def test_a_vague_requirement_gets_a_finding(
        self, db_session: Session, make_requirement: Callable[..., Requirement], project: Project
    ) -> None:
        requirement = make_requirement("The app shall be fast.", source_req_id="REQ-1")
        finding = classify_requirement(
            db_session, requirement.id, LLMClient(FakeTransport([_single_reply()]))
        )

        assert finding is not None
        assert finding.requirement_id == requirement.id and finding.project_id == project.id
        assert finding.severity is not None
        assert requirement.single_checked_version == requirement.current_version


# ── Celery wrappers ──────────────────────────────────────────────────────────────────────────
@pytest.fixture
def scope(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    sessions: list[object] = []

    @contextmanager
    def session_scope() -> Iterator[object]:
        session = object()
        sessions.append(session)
        yield session

    monkeypatch.setattr(tasks, "session_scope", session_scope)
    monkeypatch.setattr(tasks, "get_llm_client", lambda: "llm")
    return sessions


def _returning(value: object, seen: list[tuple[Any, ...]]) -> Callable[..., object]:
    def fake(db: object, subject_id: uuid.UUID, llm: object, *, run_id: uuid.UUID | None) -> object:
        seen.append((db, subject_id, llm, run_id))
        if isinstance(value, Exception):
            raise value
        return value

    return fake


WRAPPERS = [
    (tasks.classify_pair_task, "classify_candidate_pair"),
    (tasks.classify_requirement_task, "classify_requirement"),
]


@pytest.mark.unit
@pytest.mark.parametrize(("task", "target"), WRAPPERS)
class TestWrappers:
    def test_no_llm_configured_does_nothing(
        self, task: Any, target: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(tasks, "get_llm_client", lambda: None)
        monkeypatch.setattr(tasks, target, _returning(AssertionError("called"), []))

        assert task.run(str(uuid.uuid4())) is None

    def test_returns_the_finding_id_and_passes_the_run(
        self, task: Any, target: str, scope: list[object], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[tuple[Any, ...]] = []
        finding = SimpleNamespace(id=uuid.uuid4())
        monkeypatch.setattr(tasks, target, _returning(finding, seen))
        subject, run = uuid.uuid4(), uuid.uuid4()

        assert task.run(str(subject), str(run)) == str(finding.id)
        assert seen == [(scope[0], subject, "llm", run)]

    def test_no_finding_and_no_run(
        self, task: Any, target: str, scope: list[object], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[tuple[Any, ...]] = []
        monkeypatch.setattr(tasks, target, _returning(None, seen))

        assert task.run(str(uuid.uuid4())) is None
        assert seen[0][3] is None

    def test_an_unavailable_provider_is_raised_for_celery_to_retry(
        self, task: Any, target: str, scope: list[object], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(tasks, target, _returning(LLMUnavailableError("503"), []))

        with pytest.raises(LLMUnavailableError):
            task.run(str(uuid.uuid4()))

    @pytest.mark.parametrize(
        "error",
        [LLMOutputError("bad"), BudgetExceededError(None), ConflictError("setup")],
        ids=["llm-error", "budget", "app-error"],
    )
    def test_other_errors_are_logged_and_swallowed(
        self,
        task: Any,
        target: str,
        error: Exception,
        scope: list[object],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(tasks, target, _returning(error, []))

        assert task.run(str(uuid.uuid4())) is None
