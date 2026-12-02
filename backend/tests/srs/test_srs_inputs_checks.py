"""What an updated SRS is written from and checked against (Bansil — US-57, US-61, FR-106, FR-107,
DR-22, DR-25).

Section inputs with decisions on closed issues and the change log since the last version; the
readiness checklist's open questions, accepted risks and open issues; and the fidelity check's
duplicated, re-proposed and too-short-to-match requirements.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.graph import changelog
from app.models import (
    Clarification,
    Finding,
    FindingCategory,
    Issue,
    IssueRequirement,
    Project,
    Requirement,
    RequirementState,
    RequirementTransition,
    Severity,
    SuggestionFeedback,
    User,
)
from app.models.srs import SrsDocument, SrsSection
from app.models.suggestion import ACCEPTED, ACCEPTED_EDITED, Suggestion
from app.srs import fidelity, outline, readiness
from app.srs import inputs as section_inputs


def _finding(db: Session, project: Project, requirement: Requirement, **extra: Any) -> Finding:
    finding = Finding(project_id=project.id, requirement_id=requirement.id,
                      category=FindingCategory.AMBIGUOUS, confidence=0.8, rationale="r",
                      original_ai_output={}, **extra)  # fmt: skip
    db.add(finding)
    db.flush()
    return finding


def _issue(db: Session, project: Project, requirement: Requirement, number: int,
           **extra: Any) -> Issue:  # fmt: skip
    issue = Issue(project_id=project.id, number=number, title=f"Issue {number}", **extra)
    db.add(issue)
    db.flush()
    db.add(IssueRequirement(issue_id=issue.id, requirement_id=requirement.id))
    return issue


def _accepted(db: Session, project: Project, finding: Finding, action: str) -> None:
    suggestion = Suggestion(finding_id=finding.id, project_id=project.id, category="Ambiguous",
                            options=[])  # fmt: skip
    db.add(suggestion)
    db.flush()
    db.add(
        SuggestionFeedback(
            suggestion_id=suggestion.id, action=action, final_text="Edited.", option_index=0
        )
    )


def test_inputs_carry_decisions_and_the_change_log_since_the_last_version(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    requirement = make_requirement("Sessions expire.", source_req_id="REQ-1")
    edited, offered = (_finding(db_session, project, requirement) for _ in range(2))
    _accepted(db_session, project, edited, ACCEPTED_EDITED)
    _accepted(db_session, project, offered, ACCEPTED)
    _issue(db_session, project, requirement, 1, status="closed", closed_by=user.id,
           close_reason="finding_resolved", finding_id=edited.id,
           decision={"rule_name": "Security first"})  # fmt: skip
    _issue(db_session, project, requirement, 2, status="closed", close_reason="manual",
           finding_id=offered.id)  # fmt: skip
    _issue(db_session, project, requirement, 3, status="closed", close_reason="manual")
    _issue(db_session, project, requirement, 4)  # open: not a decision
    previous = SrsDocument(project_id=project.id, baseline_revision=1, status="published",
                           version_label="v1.0", published_at=datetime.now(UTC))  # fmt: skip
    db_session.add(previous)
    for revision, sentence in (
        (1, "Riya added REQ-0."),
        (2, "Riya merged RCR-5: REQ-1 is now v2."),
    ):
        changelog.record(db_session, project.id, revision=None, baseline_revision=revision,
                         actor_id=user.id, kind="merged", sentences=[sentence], node_ids=[],
                         edge_ids=[], counts={})  # fmt: skip
    document = SrsDocument(project_id=project.id, baseline_revision=2, status="draft",
                           requirements=[{"requirement_id": str(requirement.id), "label": "REQ-1",
                                          "group": "Patients"}])  # fmt: skip
    db_session.add(document)
    db_session.commit()

    data = section_inputs.build(db_session, project, document)

    assert data.values["previous_version"] == "v1.0"
    assert data.values["change_log"] == ["Riya merged RCR-5: REQ-1 is now v2."]
    assert data.values["decisions"] == [
        {"key": "ISS-1", "title": "Issue 1", "decided_by": user.full_name,
         "rule": "Security first", "reason": "finding resolved",
         "chosen_option": "an AI suggestion accepted after editing"},
        {"key": "ISS-2", "title": "Issue 2", "decided_by": None, "rule": None, "reason": "manual",
         "chosen_option": "an AI suggestion accepted as offered"},
        {"key": "ISS-3", "title": "Issue 3", "decided_by": None, "rule": None, "reason": "manual",
         "chosen_option": None},
    ]  # fmt: skip
    assert data.known_ids == {"REQ-1", "ISS-1", "ISS-2", "ISS-3", "RCR-5"}
    assert data.values["stakeholder_groups"] == ["Patients"]


def test_readiness_counts_open_questions_unrisked_high_findings_and_open_issues(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    risked = make_requirement("Risked.", source_req_id="REQ-1", current_version=2)
    plain = make_requirement("Plain.", source_req_id="REQ-2")
    asked = _finding(db_session, project, plain)
    db_session.add(Clarification(finding_id=asked.id, question="Which timeout?"))
    _finding(db_session, project, risked, severity=Severity.HIGH)
    high = _finding(db_session, project, plain, severity=Severity.HIGH)
    db_session.add_all(
        [
            RequirementTransition(requirement_id=risked.id, from_state=RequirementState.PROPOSED,
                                  to_state=RequirementState.APPROVED, version=2, actor_id=user.id,
                                  reason="ok", accepted_risk=True),
            # An older version's accepted risk does not cover the current one.
            RequirementTransition(requirement_id=plain.id, from_state=RequirementState.PROPOSED,
                                  to_state=RequirementState.APPROVED, version=0, actor_id=user.id,
                                  reason="old", accepted_risk=True),
        ]
    )  # fmt: skip
    issue = _issue(db_session, project, plain, 9)
    db_session.commit()

    checks = {c.key: c for c in readiness.check(db_session, [risked.id, plain.id, uuid.uuid4()])}

    assert checks["open_questions"].links == [{"type": "finding", "id": str(asked.id),
                                               "key": "REQ-2"}]  # fmt: skip
    assert [link["id"] for link in checks["high_findings"].links] == [str(high.id)]
    assert checks["open_issues"].links == [{"type": "issue", "id": str(issue.id), "key": "ISS-9"}]
    assert [c.key for c in readiness.blocking(list(checks.values()))] == [
        "open_questions",
        "high_findings",
        "open_issues",
    ]


def test_fidelity_reports_duplicates_and_ignores_included_or_short_proposals(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    included = make_requirement("Users shall sign in with the clinic SSO every day.",
                                source_req_id="REQ-1", state=RequirementState.PROPOSED)  # fmt: skip
    make_requirement("Log in.", source_req_id="REQ-2", state=RequirementState.PROPOSED)
    item = {"requirement_id": str(included.id), "label": "REQ-1", "body": included.body}
    document = SrsDocument(id=uuid.uuid4(), project_id=project.id, requirements=[item])
    block = outline.requirement_block(item)
    sections = [
        SrsSection(key="3.1_functional", kind="requirements", body=block + "\n\n" + block),
        SrsSection(key="1.1_purpose", kind="narrative", body="Users can Log in. See REQ-1."),
    ]

    report = fidelity.check(db_session, document, sections)

    assert [(f.code, f.message) for f in report.failures] == [
        ("duplicated", "REQ-1 appears 2 times")
    ]


def test_fidelity_matches_each_statement_to_its_printed_id(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> None:
    """DR-25: a statement counts only under its own label; anything else is named."""
    first = make_requirement("Users shall sign in with SSO.", source_req_id="REQ-1")
    second = make_requirement("Sessions shall end after 10 minutes.", source_req_id="REQ-2")
    items = [
        {"requirement_id": str(r.id), "label": r.source_req_id, "body": r.body}
        for r in (first, second)
    ]
    document = SrsDocument(id=uuid.uuid4(), project_id=project.id, requirements=items)
    swapped = {**items[0], "body": second.body}  # REQ-1 printed with REQ-2's statement
    body = "\n\n".join(
        [
            outline.requirement_block(swapped),
            outline.requirement_block(items[1]),
            "> " + first.body,  # a baseline statement with no printed ID above it
            "> Admins shall approve every refund.",  # not in the baseline at all
        ]
    )
    sections = [SrsSection(key="3.1_functional", kind="requirements", body=body)]

    report = fidelity.check(db_session, document, sections)

    assert sorted((f.code, f.message) for f in report.failures) == sorted(
        [
            ("missing", "REQ-1 missing"),
            ("not_baseline", "REQ-1 has no matching baseline statement"),
            ("duplicated", "Extra unlabelled baseline quote"),
            ("not_baseline", "Unlabelled quote has no matching baseline statement"),
        ]
    )
