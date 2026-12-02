"""Dashboard filters narrow the requirements first (Parth — US-13, FR-27, FR-28)."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.models import Project, Requirement, RequirementState, User
from app.services.analytics import Filters, project_dashboard


def test_each_requirement_filter_narrows_the_count(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    payments = make_requirement(
        "The system shall pay.",
        req_type="functional",
        stakeholder_group="Finance",
        owner_id=user.id,
        priority="must",
        state=RequirementState.APPROVED,
    )
    make_requirement("The system shall be fast.", req_type="non_functional", priority="could")
    make_requirement("The system shall be audited.", stakeholder_group="Audit")

    def count(filters: Filters) -> int:
        result = project_dashboard(db_session, project, filters)
        assert result["filters"] == filters.as_json()
        total: int = result["requirements"]["total"]
        return total

    assert count(Filters()) == 3
    assert count(Filters(requirement_id=payments.id)) == 1
    assert count(Filters(req_type="non_functional")) == 1
    assert count(Filters(stakeholder_group="finance")) == 1
    assert count(Filters(owner_id=user.id)) == 1
    assert count(Filters(state=RequirementState.APPROVED)) == 1
    assert count(Filters(priority="could")) == 1
    assert count(Filters(priority="wont")) == 0
