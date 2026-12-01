"""Change intake read helpers: a requirement's text at a version, and views of no requests (Bansil —
US-33, FR-62, US-12)."""

import pytest
from sqlalchemy.orm import Session

from app.intake import change_intake
from app.models import Project, RequirementVersion, User
from tests.analysis_helpers import make_post


def test_the_text_at_a_version_falls_back_to_the_current_text(
    db_session: Session, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Version one.")
    requirement.body, requirement.current_version = "Version two.", 2
    db_session.add(RequirementVersion(requirement_id=requirement.id, version_no=2,
                                      body_snapshot="Version two.", changed_by=user.id))  # fmt: skip
    db_session.commit()

    assert change_intake.body_at(db_session, requirement, 1) == "Version one."
    assert change_intake.body_at(db_session, requirement, 2) == "Version two."
    assert change_intake.body_at(db_session, requirement, 7) == "Version two."


def test_no_change_requests_have_no_views(db_session: Session) -> None:
    assert change_intake.views(db_session, []) == []


@pytest.mark.unit
def test_resolved_numbers_merge_the_reason_and_the_explicit_list() -> None:
    reason = "Fixes ISS-3 and closes iss-1; see ISS-9"
    assert change_intake.resolved_numbers(reason, [2, 3]) == [1, 2, 3]
