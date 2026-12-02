"""Result card edges (Keval — US-31, FR-57, DR-21): where a card cannot be posted, an unchanged
card is left alone, clarification questions and missing pairs, owners named once, and a card
that would overflow the message limit."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.classification import result_card
from app.classification.result_card import CLEAN, publish_card, render
from app.models import (
    AnalysisRunStatus,
    AnalysisScope,
    Channel,
    FindingCategory,
    Message,
    Requirement,
    Severity,
)
from app.models.channel import MAX_MESSAGE_CHARS

pytestmark = pytest.mark.unit


class _FakeSession:
    """``get`` by model, and ``scalars`` / ``scalar`` answered in call order."""

    def __init__(
        self,
        rows: dict[type, Any] | None = None,
        scalars: list[list[Any]] | None = None,
        scalar: Any = None,
    ) -> None:
        self._rows = rows or {}
        self._scalars = scalars or []
        self._scalar = scalar

    def get(self, model: type, _id: uuid.UUID) -> Any:
        return self._rows.get(model)

    def scalars(self, _statement: object) -> list[Any]:
        return self._scalars.pop(0)

    def scalar(self, _statement: object) -> Any:
        return self._scalar


def _run(scope: AnalysisScope = AnalysisScope.REQUIREMENT) -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(),
        scope=scope,
        subject_id=uuid.uuid4(),
        status=AnalysisRunStatus.DONE,
        finished_at=None,
        created_at=None,
        error_message=None,
        pairs_failed=0,
        checks_failed=0,
    )


def _requirement(label: str = "REQ-1", owner: uuid.UUID | None = None) -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        source_req_id=label,
        owner_id=owner,
        origin_message_id=uuid.uuid4(),
    )


def _finding(pair_id: uuid.UUID | None = None, text: str = "They disagree.") -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(),
        candidate_pair_id=pair_id,
        category=FindingCategory.CONFLICTING,
        severity=Severity.MEDIUM,
        explanation=text,
        rationale=text,
        confidence=0.8,
        created_at=datetime.now(UTC),
    )


class TestNowhereToPost:
    def test_a_document_run_has_no_card(self) -> None:
        assert publish_card(_FakeSession(), _run(AnalysisScope.DOCUMENT)) is None  # type: ignore[arg-type]

    def test_a_missing_requirement_has_no_card(self) -> None:
        assert publish_card(_FakeSession(), _run()) is None  # type: ignore[arg-type]

    def test_a_requirement_that_was_not_posted_has_no_card(self) -> None:
        requirement = _requirement()
        requirement.origin_message_id = None
        db = _FakeSession({Requirement: requirement})

        assert publish_card(db, _run()) is None  # type: ignore[arg-type]

    def test_a_deleted_post_has_no_card(self) -> None:
        db = _FakeSession({Requirement: _requirement()})

        assert publish_card(db, _run()) is None  # type: ignore[arg-type]

    def test_a_post_whose_channel_is_gone_has_no_card(self) -> None:
        root = SimpleNamespace(id=uuid.uuid4(), channel_id=uuid.uuid4())
        db = _FakeSession({Requirement: _requirement(), Message: root})

        assert publish_card(db, _run()) is None  # type: ignore[arg-type]


def test_an_unchanged_card_is_returned_without_rewriting_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = _run()
    requirement = _requirement()
    root = SimpleNamespace(id=uuid.uuid4(), channel_id=uuid.uuid4())
    body = render(_FakeSession(scalars=[]), run, requirement, [])  # type: ignore[arg-type]
    payload = {
        "run_id": str(run.id),
        "requirement_id": str(requirement.id),
        "label": "REQ-1",
        "status": "done",
        "finding_ids": [],
    }
    existing = SimpleNamespace(body=body, payload=payload)
    db = _FakeSession(
        {Requirement: requirement, Message: root, Channel: SimpleNamespace(id=root.channel_id)},
        scalars=[[]],  # the run's findings
        scalar=existing,
    )

    def no_rewrite(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("an unchanged card is not rewritten")

    monkeypatch.setattr(result_card.message_service, "update_system_message", no_rewrite)

    assert publish_card(db, run) is existing  # type: ignore[arg-type]
    assert CLEAN in body


def test_questions_missing_pairs_and_shared_owners() -> None:
    owner = uuid.uuid4()
    requirement = _requirement(owner=owner)
    other = _requirement("REQ-9", owner=owner)  # the same owner: mentioned once
    pair = SimpleNamespace(
        id=uuid.uuid4(), requirement_a_id=other.id, requirement_b_id=requirement.id
    )
    with_question = _finding(pair.id)
    pair_gone = _finding(uuid.uuid4())
    db = _FakeSession(
        scalars=[
            [pair],  # pairs of the findings; the second pair no longer exists
            [other],  # the other requirements
            [SimpleNamespace(finding_id=with_question.id, question="Which timeout applies?")],
        ]
    )

    body = render(db, _run(), requirement, [with_question, pair_gone])  # type: ignore[arg-type]

    lines = body.splitlines()
    assert lines[1].startswith("• Conflicting with REQ-9 · medium · 80% confidence")
    assert lines[2] == "  Clarification: Which timeout applies?"
    assert lines[3].startswith("• Conflicting · medium")  # no pair: the bare category
    assert lines[-1] == f"Owners: <@{owner}>"


def test_a_card_that_would_overflow_counts_the_findings_left_out() -> None:
    findings = [_finding(text="x " * 400) for _ in range(30)]
    db = _FakeSession(scalars=[[]])  # no clarification questions

    body = render(db, _run(), _requirement(), findings)  # type: ignore[arg-type]

    assert len(body) <= MAX_MESSAGE_CHARS
    last = body.splitlines()[-1]
    shown = body.count("• Conflicting")
    assert 0 < shown < 30
    assert last == f"…and {30 - shown} more — open the analysis to see them all."
