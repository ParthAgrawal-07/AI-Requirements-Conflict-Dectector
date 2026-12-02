"""Requirement drafts, from-suggestion checks and composer fields at the service level
(Bansil — FR-81, FR-55, US-51, US-45)."""

import uuid
from collections.abc import Callable

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ConflictError
from app.intake import drafts, from_suggestion
from app.intake.schemas import DraftFields
from app.models import Project, Requirement, RequirementDraft, RequirementState, User


def test_two_drafts_in_one_project_are_both_listed(
    db_session: Session, project: Project, user: User
) -> None:
    first = drafts.create_draft(db_session, user, project_id=project.id, fields=DraftFields())
    second = drafts.create_draft(
        db_session, user, project_id=project.id, fields=DraftFields(tags=["a"])
    )

    listed = drafts.list_drafts(db_session, user, project_id=project.id)

    assert {d.id for d in listed} == {first.id, second.id}


def test_deleting_without_commit_only_flushes(
    db_session: Session, project: Project, user: User
) -> None:
    draft = drafts.create_draft(db_session, user, project_id=project.id, fields=DraftFields())

    drafts.delete_draft(db_session, draft, commit=False)

    assert (
        db_session.scalar(select(RequirementDraft).where(RequirementDraft.id == draft.id)) is None
    )
    assert db_session.in_transaction()


def test_an_unknown_suggestion_is_refused(
    db_session: Session, user: User, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()

    with pytest.raises(BadRequestError) as raised:
        from_suggestion.accepted_suggestion(db_session, user, requirement, uuid.uuid4())

    assert raised.value.code == "unknown_suggestion"


def test_an_approved_requirement_is_not_superseded_by_a_post(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    approved = make_requirement(state=RequirementState.APPROVED, owner_id=user.id)

    with pytest.raises(ConflictError) as raised:
        from_suggestion.check_supersede(db_session, user, project.id, approved.id)

    assert raised.value.code == "not_a_proposal"


@pytest.mark.unit
@pytest.mark.parametrize("tag", ["  ", "x" * 41])
def test_blank_or_long_tags_are_refused(tag: str) -> None:
    with pytest.raises(ValidationError, match="Tags must be 1"):
        DraftFields(tags=[tag])


@pytest.mark.unit
def test_tags_are_trimmed_and_deduplicated() -> None:
    assert DraftFields(tags=[" ui ", "ui", "auth"]).tags == ["ui", "auth"]


def test_drafts_beyond_the_cap_are_refused(
    db_session: Session, project: Project, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drafts, "MAX_DRAFTS_PER_PROJECT", 1)
    drafts.create_draft(db_session, user, project_id=project.id, fields=DraftFields())

    with pytest.raises(ConflictError) as raised:
        drafts.create_draft(db_session, user, project_id=project.id, fields=DraftFields())

    assert raised.value.code == "too_many_drafts"
