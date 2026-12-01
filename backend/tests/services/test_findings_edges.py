"""Findings read side edge paths: confidence filters, a corrupt row isolated from its page, one
run's findings and missing findings or projects (Keval — US-07, US-31, FR-13, FR-14, NFR-17)."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    CandidatePair,
    Finding,
    FindingCategory,
    Project,
    Requirement,
    RequirementOrigin,
    Severity,
    User,
)
from app.services import findings as service
from app.services.access import Scope, build_access_context


def single(db: Session, project: Project, requirement: Requirement, confidence: float,
           **kw: object) -> Finding:  # fmt: skip
    row = Finding(project_id=project.id, requirement_id=requirement.id, confidence=confidence,
                  category=FindingCategory.AMBIGUOUS, rationale="r", original_ai_output={},
                  **kw)  # fmt: skip
    db.add(row)
    db.commit()
    return row


def test_the_confidence_filter_splits_at_the_threshold(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()
    low = single(db_session, project, requirement, 0.1)
    high = single(db_session, project, requirement, 0.99, severity=Severity.HIGH)

    lows, _ = service.list_findings(db_session, project, low_confidence=True)
    highs, _ = service.list_findings(db_session, project, low_confidence=False)

    assert [v.finding.id for v in lows] == [low.id] and lows[0].low_confidence
    assert [v.finding.id for v in highs] == [high.id] and not highs[0].low_confidence
    severe, total = service.list_findings(db_session, project, severity=Severity.HIGH)
    assert [v.finding.id for v in severe] == [high.id] and total == 1


def test_a_finding_about_another_projects_pair_is_left_out_of_its_page(
    db_session: Session,
    project: Project,
    user: User,
    make_project: Callable[..., Project],
    make_requirement: Callable[..., Requirement],
) -> None:
    good = single(db_session, project, make_requirement(), 0.5)
    other = make_project()
    a = Requirement(project_id=other.id, body="A.", origin=RequirementOrigin.POST)
    b = Requirement(project_id=other.id, body="B.", origin=RequirementOrigin.POST)
    db_session.add_all([a, b])
    db_session.flush()
    first, second = CandidatePair.ordered(a.id, b.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.5)
    db_session.add(pair)
    db_session.flush()
    corrupt = Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                      category=FindingCategory.CONFLICTING, rationale="r",
                      original_ai_output={})  # fmt: skip
    db_session.add(corrupt)
    db_session.commit()

    views, total = service.list_findings(db_session, project)

    assert total == 2 and [v.finding.id for v in views] == [good.id]
    with pytest.raises(NotFoundError):
        service.get_finding(db_session, corrupt.id, user, project.workspace_id)


def test_one_runs_findings(
    db_session: Session,
    project: Project,
    user: User,
    make_project: Callable[..., Project],
    make_requirement: Callable[..., Requirement],
) -> None:
    requirement = make_requirement()
    run = AnalysisRun(project_id=project.id, scope=AnalysisScope.REQUIREMENT,
                      subject_id=requirement.id, status=AnalysisRunStatus.DONE)  # fmt: skip
    db_session.add(run)
    db_session.flush()
    found = single(db_session, project, requirement, 0.8, analysis_run_id=run.id)
    single(db_session, project, requirement, 0.9, analysis_run_id=run.id, is_stale=True)
    ctx = build_access_context(db_session, user, Scope(project.workspace_id, project.id))

    loaded, views = service.run_findings(db_session, ctx, run.id)

    assert loaded.id == run.id
    assert [(v.finding.id, [r.id for r in v.requirements]) for v in views] == [
        (found.id, [requirement.id])
    ]
    elsewhere = build_access_context(db_session, user, Scope(project.workspace_id,
                                                             make_project().id))  # fmt: skip
    for context, run_id in ((ctx, uuid.uuid4()), (elsewhere, run.id)):
        with pytest.raises(NotFoundError):
            service.run_findings(db_session, context, run_id)


def test_a_missing_finding_or_project_is_not_found(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(NotFoundError):
        service.get_finding(db_session, uuid.uuid4(), user, project.workspace_id)
    finding = single(db_session, project, make_requirement(), 0.5)
    real_get = db_session.get

    def get(model: object, ident: object, **kw: object) -> object:
        return None if model is Project else real_get(model, ident, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(db_session, "get", get)
    with pytest.raises(NotFoundError):
        service.get_finding(db_session, finding.id, user, project.workspace_id)
