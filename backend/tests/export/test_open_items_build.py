"""Open-items report edges (Bansil — US-57, US-59, FR-102, DR-22).

A decision owner resolved for an open issue, one name lookup per person, and a merge made over a
High finding listed as an accepted risk.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.export import open_items
from app.models import AuditAction, AuditLog, Issue, Project, Requirement, User
from app.services.decision_rules import BUILT_IN


def test_issue_owners_cached_names_and_risky_merges(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    first = make_requirement("First proposal.", source_req_id="REQ-1", owner_id=user.id)
    make_requirement("Second proposal.", source_req_id="REQ-2", owner_id=user.id)
    db_session.add_all(
        [
            Issue(project_id=project.id, number=3, title="Who decides", author_id=user.id,
                  decision=BUILT_IN.as_json()),
            AuditLog(workspace_id=project.workspace_id, actor_id=user.id,
                     requirement_id=first.id, action=AuditAction.CHANGE_REQUEST_MERGED,
                     details={"accepted_risk": True, "accepted_risk_reason": "Go-live"}),
            AuditLog(workspace_id=project.workspace_id, actor_id=user.id,
                     requirement_id=first.id, action=AuditAction.CHANGE_REQUEST_MERGED,
                     details={"accepted_risk": False}),
        ]
    )  # fmt: skip
    db_session.commit()

    report = open_items.build(
        db_session, project, baseline_revision=1, baseline_label=None,
        generated_at=datetime(2027, 1, 3, tzinfo=UTC),
    )  # fmt: skip

    assert [p["owner"] for p in report.proposed] == [user.full_name, user.full_name]
    (issue,) = report.issues
    assert (issue["key"], issue["decision_owner"]) == ("ISS-3", "the requirement owner")
    (risk,) = report.accepted_risks
    assert risk["requirement"] == "REQ-1"
    assert risk["what"] == "merged a change request with a High finding open"
    assert (risk["reason"], risk["by"]) == ("Go-live", user.full_name)
    text = open_items.to_markdown(report)
    assert "- ISS-3: Who decides — decision owner: the requirement owner" in text
    assert "- REQ-1: merged a change request with a High finding open — Go-live (Test User)" in text
