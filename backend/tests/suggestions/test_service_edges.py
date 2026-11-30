"""Suggestion service edge paths: examples without text, generation of a decided or orphaned
suggestion, anonymous preferences, prefill refusals, feedback validation and regeneration counts
(Madhav — US-45, FR-68, FR-94, NFR-36, DR-04)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.classification.llm_client import FakeTransport, LLMClient
from app.core.errors import BadRequestError, ConflictError, ForbiddenError
from app.core.permissions import DefaultRole
from app.models import (
    CandidatePair,
    Finding,
    FindingCategory,
    Project,
    Requirement,
    User,
)
from app.models.suggestion import (
    FAILED,
    PENDING,
    READY,
    SUPERSEDED,
    Suggestion,
    SuggestionFeedback,
)
from app.services.access import AccessContext, Scope, build_access_context
from app.suggestions import service

OPTIONS: list[dict[str, Any]] = [
    {"text": "Sessions shall time out after 15 minutes.", "target_requirement_id": None},
]


@pytest.fixture
def finding(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> Finding:
    a = make_requirement("Sessions shall time out after 30 minutes.", source_req_id="REQ-1")
    b = make_requirement("Sessions shall time out after 5 minutes.", source_req_id="REQ-2")
    first, second = CandidatePair.ordered(a.id, b.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.8)
    db_session.add(pair)
    db_session.flush()
    row = Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                  category=FindingCategory.CONFLICTING, rationale="Different timeouts.",
                  original_ai_output={})  # fmt: skip
    db_session.add(row)
    db_session.commit()
    return row


def suggestion_for(
    db: Session,
    finding: Finding,
    *,
    status: str = READY,
    options: list[dict[str, Any]] | None = None,
) -> Suggestion:
    row = Suggestion(finding_id=finding.id, project_id=finding.project_id,
                     category=finding.category.value, status=status,
                     options=OPTIONS if options is None else options)  # fmt: skip
    db.add(row)
    db.commit()
    return row


def ctx_for(db: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db, user, Scope(project.workspace_id, project.id))


# ── examples and generation ──────────────────────────────────────────────────────────────────
def test_an_example_without_text_is_skipped(
    db_session: Session, project: Project, finding: Finding, user: User
) -> None:
    row = suggestion_for(db_session, finding, options=[])
    db_session.add(SuggestionFeedback(suggestion_id=row.id, user_id=user.id, action="accepted",
                                      option_index=0))  # fmt: skip
    project.use_feedback_examples = True
    db_session.commit()

    assert service.examples(db_session, project, "Conflicting") == []


def test_generating_an_unknown_or_decided_suggestion_changes_nothing(
    db_session: Session, finding: Finding
) -> None:
    llm = LLMClient(FakeTransport([]))
    assert service.generate(db_session, uuid.uuid4(), llm) is None
    row = suggestion_for(db_session, finding, status=READY)
    assert service.generate(db_session, row.id, llm) is row
    assert row.status == READY


def test_a_stale_finding_fails_its_suggestion(db_session: Session, finding: Finding) -> None:
    row = suggestion_for(db_session, finding, status=PENDING)
    finding.is_stale = True
    db_session.commit()

    service.generate(db_session, row.id, LLMClient(FakeTransport([])))

    assert (row.status, row.error) == (FAILED, "finding_gone")


def test_a_failed_suggestion_is_asked_for_again(db_session: Session, finding: Finding) -> None:
    old = suggestion_for(db_session, finding, status=FAILED)
    new, created = service.request(db_session, finding)
    assert created and new.id != old.id and old.status == SUPERSEDED


# ── preferences ─────────────────────────────────────────────────────────────────────────────
def test_a_preference_of_a_deleted_user_is_not_shown(
    db_session: Session, finding: Finding, user: User
) -> None:
    row = suggestion_for(db_session, finding)
    db_session.add_all(
        [
            SuggestionFeedback(
                suggestion_id=row.id, user_id=None, action="prefer", option_index=0
            ),  # fmt: skip
            SuggestionFeedback(
                suggestion_id=row.id, user_id=user.id, action="prefer", option_index=0
            ),  # fmt: skip
        ]
    )
    db_session.commit()

    assert service.preferences(db_session, row) == [(user, 0)]


# ── feedback validation ─────────────────────────────────────────────────────────────────────
def test_feedback_on_a_suggestion_that_is_not_ready(
    db_session: Session, project: Project, finding: Finding, user: User
) -> None:
    row = suggestion_for(db_session, finding, status=PENDING)
    with pytest.raises(ConflictError) as error:
        service.record_feedback(db_session, ctx_for(db_session, user, project), row,
                                action="deferred")  # fmt: skip
    assert error.value.code == "not_ready"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"action": "prefer"}, "option_required"),
        ({"action": "prefer", "option_index": 1}, "option_required"),
        ({"action": "prefer", "option_index": -1}, "option_required"),
        (
            {"action": "accepted_edited", "option_index": 0, "final_text": "  "},
            "final_text_required",
        ),  # fmt: skip
        ({"action": "regenerate"}, "instruction_required"),
        ({"action": "regenerate", "instruction": "   "}, "instruction_required"),
    ],
)
def test_invalid_feedback_is_refused(
    db_session: Session,
    project: Project,
    finding: Finding,
    user: User,
    kwargs: dict[str, Any],
    code: str,
) -> None:
    row = suggestion_for(db_session, finding)
    with pytest.raises(BadRequestError) as error:
        service.record_feedback(db_session, ctx_for(db_session, user, project), row, **kwargs)
    assert error.value.code == code
    assert db_session.query(SuggestionFeedback).count() == 0


def test_only_reviewers_give_expert_ratings(
    db_session: Session, project: Project, finding: Finding, make_user: Callable[..., User]
) -> None:
    viewer = make_user(role=DefaultRole.VIEWER)
    row = suggestion_for(db_session, finding)
    with pytest.raises(ForbiddenError):
        service.record_feedback(db_session, ctx_for(db_session, viewer, project), row,
                                action="expert_rating", option_index=0, expert_rating=4)  # fmt: skip


def test_an_option_without_a_target_cannot_be_accepted(
    db_session: Session, project: Project, finding: Finding, user: User
) -> None:
    row = suggestion_for(db_session, finding)
    with pytest.raises(BadRequestError) as error:
        service.record_feedback(db_session, ctx_for(db_session, user, project), row,
                                action="accepted", option_index=0)  # fmt: skip
    assert error.value.code == "no_target"


def test_an_option_whose_target_is_gone_cannot_be_accepted(
    db_session: Session, project: Project, finding: Finding, user: User
) -> None:
    gone = [{"text": "T.", "target_requirement_id": str(uuid.uuid4())}]
    row = suggestion_for(db_session, finding, options=gone)
    with pytest.raises(ConflictError) as error:
        service.record_feedback(db_session, ctx_for(db_session, user, project), row,
                                action="accepted", option_index=0)  # fmt: skip
    assert error.value.code == "target_gone"


# ── regeneration and stats ──────────────────────────────────────────────────────────────────
def test_regenerating_supersedes_and_is_counted(
    db_session: Session, project: Project, finding: Finding, user: User
) -> None:
    row = suggestion_for(db_session, finding)
    service.record_feedback(db_session, ctx_for(db_session, user, project), row, action="prefer",
                            option_index=0)  # fmt: skip

    result = service.record_feedback(db_session, ctx_for(db_session, user, project), row,
                                     action="regenerate", instruction=" Keep 30 minutes ",
                                     option_index=2)  # fmt: skip

    assert result.feedback.option_index is None  # only choices name an option
    assert result.feedback.instruction == "Keep 30 minutes"
    assert result.regenerated is not None and result.regenerated.instruction == "Keep 30 minutes"
    assert row.status == SUPERSEDED
    stats = service.stats(db_session, project)
    assert stats["regenerations"] == 1
    assert stats["by_status"] == {SUPERSEDED: 1, PENDING: 1}
    assert stats["acceptance_rate"] is None and stats["latency_p90_seconds"] is None
