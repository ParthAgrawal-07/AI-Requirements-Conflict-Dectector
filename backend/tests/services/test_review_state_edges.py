"""Finding review edge paths: unknown findings, workspace-wide scope, a merge into itself and a
reclassification without a new category (Parth — US-10, FR-18–FR-21, ADR-06)."""

import uuid
from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models import Finding, FindingCategory, Project, Requirement, User
from app.services import review_state
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture
def finding(
    db_session: Session, project: Project, make_requirement: Callable[..., Requirement]
) -> Finding:
    row = Finding(project_id=project.id, requirement_id=make_requirement().id, confidence=0.9,
                  category=FindingCategory.AMBIGUOUS, rationale="r",
                  original_ai_output={})  # fmt: skip
    db_session.add(row)
    db_session.commit()
    return row


@pytest.fixture
def workspace_ctx(db_session: Session, user: User, project: Project) -> AccessContext:
    """A workspace-level request (no project in the path)."""
    return build_access_context(db_session, user, Scope(project.workspace_id))


def test_unknown_findings_are_not_found(db_session: Session, workspace_ctx: AccessContext) -> None:
    with pytest.raises(NotFoundError):
        review_state.review(db_session, workspace_ctx, uuid.uuid4(), "confirm")
    with pytest.raises(NotFoundError):
        review_state.reviews_of(db_session, workspace_ctx, uuid.uuid4())


def test_a_workspace_level_request_sees_the_projects_findings(
    db_session: Session, workspace_ctx: AccessContext, finding: Finding
) -> None:
    review_state.review(db_session, workspace_ctx, finding.id, "confirm")
    assert [r.action for r in review_state.reviews_of(db_session, workspace_ctx, finding.id)] == [
        "confirm"
    ]


@pytest.mark.parametrize(
    ("into_itself", "code"), [(True, "merge_into_self"), (False, "merge_target_required")]
)
def test_a_merge_needs_another_finding(
    db_session: Session,
    workspace_ctx: AccessContext,
    finding: Finding,
    into_itself: bool,
    code: str,
) -> None:
    target = finding.id if into_itself else None
    with pytest.raises(BadRequestError) as error:
        review_state.review(db_session, workspace_ctx, finding.id, "merge", merge_into=target)
    assert error.value.code == code


@pytest.mark.parametrize(
    ("category", "error_type", "code"),
    [
        (None, BadRequestError, "category_required"),
        (FindingCategory.AMBIGUOUS, ConflictError, "no_change"),
    ],
)
def test_a_reclassification_needs_a_new_category(
    db_session: Session,
    workspace_ctx: AccessContext,
    finding: Finding,
    category: FindingCategory | None,
    error_type: type[Exception],
    code: str,
) -> None:
    with pytest.raises(error_type) as error:
        review_state.review(db_session, workspace_ctx, finding.id, "reclassify",
                            category=category)  # fmt: skip
    assert getattr(error.value, "code", None) == code
    assert finding.category is FindingCategory.AMBIGUOUS
