"""Pre-flight dry run (Keval — US-51, FR-93, NFR-34): neighbours classified without storing
anything, partial results when the model misbehaves, and the budget left after the check."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.classification.budget import CountingBudget
from app.classification.llm_client import FakeTransport, LLMClient
from app.classification.preflight import LikelyFinding, PreflightResult, dry_run
from app.core.config import get_settings
from app.embeddings.incremental import embed_requirements
from app.embeddings.model import HashingEmbedder
from app.models import Project, Requirement, RequirementState
from tests.analysis_helpers import pair_reply, single_reply

DRAFT = "The app shall time out sessions after 5 minutes."


@pytest.fixture
def neighbour(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> Callable[..., Requirement]:
    project.similarity_threshold = 0.0  # the hashing embedder is crude; compare with everything
    project.confidence_threshold = 0.6
    db_session.commit()

    def build(source_req_id: str | None = None) -> Requirement:
        requirement = make_requirement(
            "Sessions shall time out after 30 minutes.",
            source_req_id=source_req_id,
            state=RequirementState.APPROVED,
        )
        embed_requirements(db_session, [requirement.id], HashingEmbedder())
        return requirement

    return build


def garbage() -> list[str]:
    """Enough invalid replies for the classifier to give up on one call."""
    return ["not json"] * (get_settings().llm_output_retries + 1)


def check(
    db: Session,
    project: Project,
    replies: list[str],
    budget: CountingBudget,
    exclude: uuid.UUID | None = None,
) -> tuple[PreflightResult, FakeTransport]:
    transport = FakeTransport(replies)
    result = dry_run(
        db,
        project,
        DRAFT,
        llm=LLMClient(transport, budget),
        embedder=HashingEmbedder(),
        budget=budget,
        exclude_requirement_id=exclude,
    )
    return result, transport


def test_without_a_model_only_lint_and_the_budget_are_returned(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    neighbour("REQ-012")

    result = dry_run(
        db_session,
        project,
        DRAFT,
        llm=None,
        embedder=HashingEmbedder(),
        budget=CountingBudget(5),
    )

    assert result.status == "unavailable"
    assert result.likely == [] and result.compared == [] and result.llm_calls == 0
    assert result.budget_remaining == 5
    assert result.budget_monthly == project.llm_budget_monthly_calls
    assert result.lint.score >= 0


def test_likely_findings_are_sorted_and_marked_below_the_confidence_threshold(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    other = neighbour(None)  # no printed ID: labelled by its id
    budget = CountingBudget(10)

    result, transport = check(
        db_session,
        project,
        [pair_reply("Conflicting", 0.3), single_reply("Ambiguous", 0.8)],
        budget,
    )

    assert result.status == "done"
    assert result.compared == [other.id]
    assert result.likely == [
        LikelyFinding(
            category="Ambiguous",
            requirement_id=None,
            label=None,
            confidence=0.8,
            rationale="The wording leaves room to guess.",
            low_confidence=False,
        ),
        LikelyFinding(
            category="Conflicting",
            requirement_id=other.id,
            label=f"item-{str(other.id)[:8]}",
            confidence=0.3,
            rationale="The two requirements set different timeouts.",
            low_confidence=True,
        ),
    ]
    assert result.llm_calls == 2 and result.budget_remaining == 8
    assert f"item-{str(other.id)[:8]}" in transport.calls[0][1]


def test_a_pair_the_model_cannot_answer_is_skipped_and_the_result_is_partial(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    neighbour("REQ-012")

    result, _ = check(db_session, project, [*garbage(), single_reply()], CountingBudget(50))

    assert result.status == "partial"
    assert result.compared == [] and result.likely == []
    assert result.llm_calls == len(garbage()) + 1


def test_no_issue_with_the_neighbour_and_an_unanswered_single_check_is_partial(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    other = neighbour("REQ-012")

    result, _ = check(db_session, project, [pair_reply("None"), *garbage()], CountingBudget(50))

    assert result.status == "partial"
    assert result.compared == [other.id] and result.likely == []


def test_the_requirement_being_changed_is_not_its_own_neighbour(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    itself = neighbour("REQ-012")

    result, transport = check(
        db_session, project, [single_reply()], CountingBudget(5), exclude=itself.id
    )

    assert result.status == "done" and result.compared == []
    assert len(transport.calls) == 1  # the draft on its own only


def test_an_exhausted_budget_stops_the_check(
    db_session: Session, project: Project, neighbour: Callable[..., Requirement]
) -> None:
    neighbour("REQ-012")

    result, transport = check(db_session, project, [pair_reply()], CountingBudget(0))

    assert result.status == "budget" and result.llm_calls == 0
    assert result.budget_remaining == 0 and transport.calls == []
