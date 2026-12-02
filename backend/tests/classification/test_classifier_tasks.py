"""Classifier skeleton (Keval): a candidate pair becomes a finding with the context version,
"None" stores nothing, and a project in Setup is never sent to the LLM."""

import json
from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.classification.classifier import Classifier, as_input
from app.classification.llm_client import FakeTransport, LLMClient
from app.classification.schemas import RequirementInput
from app.classification.tasks import classify_candidate_pair
from app.core.errors import AppError
from app.models import (
    CandidatePair,
    Finding,
    FindingCategory,
    Project,
    ProjectContext,
    ProjectStatus,
    Requirement,
)


def _reply(category: str) -> str:
    return json.dumps(
        {
            "category": category,
            "confidence": 0.9,
            "rationale": "REQ-1 and REQ-2 disagree on the timeout.",
            "dependency_direction": None,
            "evidence": [],
        }
    )


@pytest.fixture
def pair(
    db_session: Session, make_requirement: Callable[..., Requirement], project: Project
) -> CandidatePair:
    db_session.add(
        ProjectContext(
            project_id=project.id,
            version=3,
            purpose="Banking",
            field_status={"purpose": "confirmed"},
            summary="Banking",
        )
    )
    project.context_version = 3
    first = make_requirement("Sessions end after 30 minutes.", source_req_id="REQ-1")
    second = make_requirement("Sessions end after 5 minutes.", source_req_id="REQ-2")
    a_id, b_id = CandidatePair.ordered(first.id, second.id)
    candidate = CandidatePair(requirement_a_id=a_id, requirement_b_id=b_id, similarity_score=0.9)
    db_session.add(candidate)
    db_session.commit()
    return candidate


def test_a_conflict_is_stored_with_the_context_version_and_raw_output(
    db_session: Session, pair: CandidatePair
) -> None:
    transport = FakeTransport([_reply("Conflicting")])

    finding = classify_candidate_pair(db_session, pair.id, LLMClient(transport))

    assert finding is not None
    assert finding.category is FindingCategory.CONFLICTING
    assert finding.context_version == 3
    assert finding.original_ai_output["category"] == "Conflicting"
    assert transport.calls[0][1].startswith('<project_context version="3">')


def test_no_issue_stores_nothing_and_a_second_run_does_not_duplicate(
    db_session: Session, pair: CandidatePair
) -> None:
    no_issue = LLMClient(FakeTransport([_reply("None")]))
    assert classify_candidate_pair(db_session, pair.id, no_issue) is None
    # G1 (Sprint 2): the pair is "done" for these versions, so it is never sent again.
    again = FakeTransport([_reply("Duplicate")])
    assert classify_candidate_pair(db_session, pair.id, LLMClient(again)) is None
    assert again.calls == []
    assert db_session.scalars(select(Finding)).all() == []


def test_a_stored_finding_is_never_duplicated(db_session: Session, pair: CandidatePair) -> None:
    first = LLMClient(FakeTransport([_reply("Duplicate")]))
    assert classify_candidate_pair(db_session, pair.id, first) is not None
    again = FakeTransport([_reply("Duplicate")])

    assert classify_candidate_pair(db_session, pair.id, LLMClient(again)) is None
    assert again.calls == []  # already classified: the model is not asked again
    assert len(db_session.scalars(select(Finding)).all()) == 1


def test_a_project_in_setup_is_refused_before_any_llm_call(
    db_session: Session, pair: CandidatePair, project: Project
) -> None:
    project.status = ProjectStatus.SETUP
    db_session.commit()
    transport = FakeTransport([_reply("Conflicting")])

    with pytest.raises(AppError) as refused:
        classify_candidate_pair(db_session, pair.id, LLMClient(transport))

    assert refused.value.status_code == 409
    assert transport.calls == []


def test_the_printed_id_is_what_the_model_sees(
    make_requirement: Callable[..., Requirement],
) -> None:
    with_id = make_requirement("x", source_req_id="FR-2.1b")
    without = make_requirement("y")
    assert as_input(with_id).id == "FR-2.1b"
    assert as_input(without).id.startswith("item-")


def test_single_requirement_classification_validates_the_details() -> None:
    reply = json.dumps(
        {
            "category": "Ambiguous",
            "confidence": 0.8,
            "rationale": "REQ-22 says quickly without a number.",
            "vague_terms": ["quickly"],
            "missing_information": [],
        }
    )
    classifier = Classifier(LLMClient(FakeTransport([reply])))

    output = classifier.classify_single(
        RequirementInput(id="REQ-22", text="The app shall load the summary quickly.")
    )

    assert output.vague_terms == ["quickly"]


# ── ADR-35: Dependent only on pairs the similarity signal selected ────────────────────────────
def _dependent_reply() -> str:
    return json.dumps(
        {
            "category": "Dependent",
            "confidence": 0.9,
            "rationale": "REQ-2 acts on the state REQ-1 creates.",
            "dependency_direction": "B_depends_on_A",
            "evidence": [],
        }
    )


@pytest.mark.parametrize(("similarity", "stored"), [(0.45, False), (0.6, True), (0.9, True)])
def test_a_dependent_verdict_stands_only_at_the_similarity_threshold(
    db_session: Session, pair: CandidatePair, project: Project, similarity: float, stored: bool
) -> None:
    project.similarity_threshold = 0.6
    pair.similarity_score = similarity  # 0.45: reached only by the nearest or lexical signals
    db_session.commit()

    finding = classify_candidate_pair(
        db_session, pair.id, LLMClient(FakeTransport([_dependent_reply()]))
    )

    assert (finding is not None) is stored
    db_session.refresh(pair)
    assert pair.classified_at is not None  # classified either way: never sent again (G1)


def test_conflicts_below_the_threshold_are_kept(
    db_session: Session, pair: CandidatePair, project: Project
) -> None:
    project.similarity_threshold = 0.6
    pair.similarity_score = 0.45
    db_session.commit()

    finding = classify_candidate_pair(
        db_session, pair.id, LLMClient(FakeTransport([_reply("Conflicting")]))
    )

    assert finding is not None and finding.category is FindingCategory.CONFLICTING


def test_gate_dependent_touches_only_low_similarity_dependent_verdicts() -> None:
    from app.classification.classifier import gate_dependent
    from app.classification.schemas import PairClassificationOutput

    dependent = PairClassificationOutput.model_validate_json(_dependent_reply())
    conflict = PairClassificationOutput.model_validate_json(_reply("Conflicting"))

    dropped = gate_dependent(dependent, 0.5, 0.6)
    assert (dropped.category, dropped.dependency_direction, dropped.is_issue) == (
        "None",
        None,
        False,
    )
    assert gate_dependent(dependent, 0.6, 0.6) == dependent
    assert gate_dependent(conflict, 0.1, 0.6) == conflict
