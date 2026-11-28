"""ProjectContextService edge paths: summary parts, missing project, empty save, failed draft
(Bansil — US-60, FR-103, FR-104, FR-105)."""

import uuid
from collections.abc import Callable, Sequence

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.context import service
from app.context.brief import BriefValues
from app.context.drafter import BriefDrafter, SectionLike
from app.core.errors import BadRequestError, NotFoundError
from app.ingestion import DocumentSection
from app.models import Project, ProjectContext, ProjectStatus, User


def test_the_summary_lists_every_optional_part_in_order() -> None:
    values = BriefValues(
        purpose="Bank app.",
        environment="Android.",
        quality_goals="Fast.",
        constraints="SSO only.",
        regulations="RBI.",
    )

    assert service.build_summary(values) == (
        "Bank app. Environment: Android. Quality goals: Fast. Constraints: SSO only. "
        "Regulations: RBI."
    )


def test_the_summary_leaves_out_empty_parts() -> None:
    assert service.build_summary(BriefValues(scope_out="Loans.")) == "Out of scope: Loans."
    assert service.build_summary(BriefValues()) == ""


def test_a_long_summary_is_cut_at_the_word_limit() -> None:
    words = " ".join(f"w{i}" for i in range(service.MAX_SUMMARY_WORDS + 20))

    summary = service.build_summary(BriefValues(purpose=words))

    assert summary.endswith(" …")
    assert len(summary.removesuffix(" …").split()) == service.MAX_SUMMARY_WORDS


def test_saving_the_context_of_a_missing_project_is_404(db_session: Session, user: User) -> None:
    with pytest.raises(NotFoundError):
        service.save_context(
            db_session,
            project_id=uuid.uuid4(),
            actor=user,
            changes=BriefValues.model_validate({"purpose": "x"}),
        )


def test_saving_nothing_on_an_empty_brief_is_refused(
    db_session: Session, make_project: Callable[..., Project], user: User
) -> None:
    project = make_project(status=ProjectStatus.SETUP)

    with pytest.raises(BadRequestError) as raised:
        service.save_context(
            db_session, project_id=project.id, actor=user, changes=BriefValues.model_validate({})
        )

    assert raised.value.code == "context_empty"


class _Drafter(BriefDrafter):
    def draft(self, sections: Sequence[SectionLike]) -> BriefValues:
        return BriefValues(purpose="Drafted.")


def test_a_draft_that_fails_to_store_is_rolled_back(
    db_session: Session,
    make_project: Callable[..., Project],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = make_project(status=ProjectStatus.SETUP)
    rollbacks: list[bool] = []
    real_rollback = db_session.rollback

    def failing_store(*args: object, **kwargs: object) -> None:
        raise RuntimeError("storage failed")

    def counting_rollback() -> None:
        rollbacks.append(True)
        real_rollback()

    monkeypatch.setattr(service, "_store_draft", failing_store)
    monkeypatch.setattr(db_session, "rollback", counting_rollback)
    section = DocumentSection(heading="Purpose", body="x", location="p 1", order_index=0)

    with pytest.raises(RuntimeError, match="storage failed"):
        service.draft_from_sections(
            db_session, project_id=project.id, sections=[section], drafter=_Drafter()
        )

    assert rollbacks == [True]
    stored = db_session.scalar(
        select(func.count())
        .select_from(ProjectContext)
        .where(ProjectContext.project_id == project.id)
    )
    assert stored == 0
