"""Classifier skeleton (Keval): a candidate pair becomes a finding with the context version,
"None" stores nothing, and a project in Setup is never sent to the LLM."""

import json
from collections.abc import Callable

import pytest
from sqlalchemy import Engine, select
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
    RequirementOrigin,
    Workspace,
)
from tests.conftest import _run_migrations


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


def test_pair_response_is_discarded_when_requirement_changes_during_model_call(
    scratch_engine: Engine,
) -> None:
    _run_migrations(scratch_engine)
    with Session(scratch_engine, expire_on_commit=False) as setup:
        workspace = Workspace(name="Classifier timing")
        setup.add(workspace)
        setup.flush()
        project = Project(
            workspace_id=workspace.id, name="Classifier timing", status=ProjectStatus.ACTIVE
        )
        setup.add(project)
        setup.flush()
        first = Requirement(
            project_id=project.id, origin=RequirementOrigin.POST, body="Reports run Mondays."
        )
        second = Requirement(
            project_id=project.id, origin=RequirementOrigin.POST, body="Reports run Tuesdays."
        )
        setup.add_all([first, second])
        setup.flush()
        a, b = CandidatePair.ordered(first.id, second.id)
        candidate = CandidatePair(requirement_a_id=a, requirement_b_id=b, similarity_score=0.9)
        setup.add(candidate)
        setup.commit()
        pair_id, first_id = candidate.id, first.id

    class InterleavedResponse(FakeTransport):
        def send(self, system: str, user: str) -> str:
            assert "Mondays" in user
            with Session(scratch_engine) as editor:
                requirement = editor.get(Requirement, first_id)
                assert requirement is not None
                requirement.body = "Reports run Tuesdays."
                requirement.current_version = 2
                editor.commit()
            return super().send(system, user)

    with Session(scratch_engine) as worker:
        assert (
            classify_candidate_pair(
                worker, pair_id, LLMClient(InterleavedResponse([_reply("Conflicting")]))
            )
            is None
        )
        assert worker.scalars(select(Finding)).all() == []
        fresh = FakeTransport([_reply("None")])
        assert classify_candidate_pair(worker, pair_id, LLMClient(fresh)) is None
        assert len(fresh.calls) == 1 and "Mondays" not in fresh.calls[0][1]
