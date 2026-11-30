"""AI feedback report and severity override edges (Keval — US-08, US-15, FR-18, FR-42):
open findings counted, no dismissals, empty reasons, threshold bounds, and override validation."""

import uuid
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.classification import feedback_loop, severity
from app.core.errors import BadRequestError
from app.models import (
    Finding,
    FindingCategory,
    FindingStatus,
    Project,
    Requirement,
    Severity,
    User,
)


def _finding(db: Session, requirement: Requirement, status: FindingStatus) -> Finding:
    finding = Finding(
        project_id=requirement.project_id,
        document_id=requirement.document_id,
        requirement_id=requirement.id,
        category=FindingCategory.AMBIGUOUS,
        confidence=0.8,
        rationale="r",
        original_ai_output={},
        status=status,
    )
    db.add(finding)
    db.commit()
    return finding


def test_open_findings_are_counted_and_merged_ones_are_not(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement("The app shall be fast.")
    for status in (FindingStatus.FLAGGED, FindingStatus.RECLASSIFIED, FindingStatus.MERGED):
        _finding(db_session, requirement, status)

    report = feedback_loop.report(db_session, project)

    (category,) = report.categories
    assert (category.category, category.open, category.confirmed, category.dismissed) == (
        "Ambiguous",
        2,
        0,
        0,
    )
    (pattern,) = category.patterns
    assert pattern.pattern == "AI" and pattern.reasons == []
    assert pattern.false_positive_rate is None  # nothing decided yet
    assert report.surfaced == []


@pytest.mark.unit
@pytest.mark.parametrize("text", [None, "", "   \n "])
def test_a_dismissal_without_a_reason_is_grouped_as_such(text: str | None) -> None:
    assert feedback_loop._reason(text) == "(no reason given)"


@pytest.mark.unit
def test_a_long_reason_is_cut() -> None:
    cut = feedback_loop._reason("word " * 100)
    assert len(cut) == feedback_loop.MAX_REASON_CHARS + 1 and cut.endswith("…")


@pytest.mark.parametrize("threshold", [0, 101])
def test_the_threshold_stays_between_1_and_100(
    db_session: Session, project: Project, user: User, threshold: int
) -> None:
    with pytest.raises(BadRequestError) as refused:
        feedback_loop.set_threshold(db_session, project, user, threshold)

    assert refused.value.code == "invalid_threshold"
    db_session.refresh(project)
    assert project.feedback_alert_threshold == 5


class _NoProjectSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.commits = 0

    def get(self, _model: type, _id: uuid.UUID) -> Any:
        return None

    def add(self, row: object) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1


def _rule_finding() -> Finding:
    return Finding(
        project_id=uuid.uuid4(),
        category=FindingCategory.CONFLICTING,
        confidence=0.9,
        severity=Severity.LOW,
        severity_source="rule",
    )


@pytest.mark.unit
@pytest.mark.parametrize(("reason", "code"), [("   ", "reason_required"), ("x" * 501, "too_long")])
def test_an_override_needs_a_short_reason(reason: str, code: str) -> None:
    db = _NoProjectSession()
    finding = _rule_finding()
    actor = SimpleNamespace(id=uuid.uuid4())

    with pytest.raises(BadRequestError) as refused:
        severity.override(db, finding, actor, Severity.HIGH, reason)  # type: ignore[arg-type]

    assert refused.value.code == code
    assert finding.severity is Severity.LOW and db.commits == 0


@pytest.mark.unit
def test_an_override_keeps_the_rule_severity_as_the_proposal_even_without_a_project() -> None:
    db = _NoProjectSession()
    finding = _rule_finding()
    actor = SimpleNamespace(id=uuid.uuid4())

    severity.override(db, finding, actor, Severity.HIGH, "  Blocks release  ")  # type: ignore[arg-type]

    assert finding.severity is Severity.HIGH and finding.severity_proposed == "low"
    assert (finding.severity_source, finding.severity_reason) == ("reviewer", "Blocks release")
    assert finding.severity_set_by == actor.id
    assert db.added == [] and db.commits == 1  # no project: nothing to audit against
