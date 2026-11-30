"""Compliance service edge paths: reason limits, no-op protection, bulk selection rules, the queue
with an unprotected partner and the trail's filters (Parth — US-18, FR-21, FR-36, NFR-13, DR-05,
DR-12)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.models import (
    AuditAction,
    AuditLog,
    CandidatePair,
    ChangeRequest,
    Finding,
    FindingCategory,
    Project,
    Requirement,
    User,
)
from app.services import compliance
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture(autouse=True)
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.realtime import bus

    monkeypatch.setattr(bus, "publish", lambda _event: None)


@pytest.fixture
def ctx(db_session: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db_session, user, Scope(project.workspace_id, project.id))


def test_a_reason_over_the_limit_is_refused(
    db_session: Session, ctx: AccessContext, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()
    with pytest.raises(BadRequestError) as error:
        compliance.set_protection(db_session, ctx, requirement, protected=True, reason="x" * 1001)
    assert error.value.code == "too_long"


def test_protecting_twice_changes_nothing(
    db_session: Session, ctx: AccessContext, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement()
    compliance.set_protection(db_session, ctx, requirement, protected=True, reason="PCI")
    first = requirement.protected_at
    compliance.set_protection(db_session, ctx, requirement, protected=True, reason="Other")
    assert (requirement.protected_at, requirement.protection_reason) == (first, "PCI")


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"requirement_ids": [uuid.uuid4()] * 300, "labels": ["REQ-1"] * 201}, "too_many"),
        ({"labels": ["  ", ""]}, "nothing_selected"),
        ({}, "nothing_selected"),
    ],
)
def test_bulk_protection_needs_a_reasonable_selection(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    kwargs: dict[str, Any],
    code: str,
) -> None:
    with pytest.raises(BadRequestError) as error:
        compliance.protect_many(db_session, ctx, project, **kwargs)
    assert error.value.code == code


def test_bulk_protection_by_label_only_and_again(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    make_requirement: Callable[..., Requirement],
) -> None:
    requirement = make_requirement(source_req_id="REQ-1")
    rows, missing = compliance.protect_many(db_session, ctx, project, labels=["REQ-1", "REQ-9"])
    assert [r.id for r in rows] == [requirement.id] and missing == ["REQ-9"]
    again, _ = compliance.protect_many(db_session, ctx, project, labels=["REQ-1"])
    assert [r.id for r in again] == [requirement.id] and requirement.is_protected


def test_an_unprotected_project_has_an_empty_queue(db_session: Session, project: Project) -> None:
    queue = compliance.queue(db_session, project)
    assert queue.pending == [] and queue.protected == []


def test_a_finding_with_an_unprotected_partner_names_both(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    make_requirement: Callable[..., Requirement],
) -> None:
    protected = make_requirement("Card data is encrypted.", source_req_id="REQ-1")
    partner = make_requirement("Card data is logged.", source_req_id="REQ-2")
    compliance.set_protection(db_session, ctx, protected, protected=True, reason="PCI")
    first, second = CandidatePair.ordered(protected.id, partner.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.8)
    db_session.add(pair)
    db_session.flush()
    db_session.add(Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                           category=FindingCategory.CONFLICTING, rationale="r",
                           original_ai_output={}))  # fmt: skip
    db_session.commit()

    item = next(i for i in compliance.queue(db_session, project).pending if i.kind == "finding")

    assert sorted(item.labels) == ["REQ-1", "REQ-2"]


def test_the_trail_filters_by_requirement_and_time(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    one, two = make_requirement(source_req_id="REQ-1"), make_requirement(source_req_id="REQ-2")
    compliance.protect_many(db_session, ctx, project, requirement_ids=[one.id, two.id])
    change = ChangeRequest(project_id=project.id, requirement_id=one.id, number=1,
                           proposer_id=user.id, base_version=1, proposed_body="New.",
                           reason="r")  # fmt: skip
    db_session.add(change)
    db_session.flush()
    db_session.add(AuditLog(workspace_id=project.workspace_id, actor_id=user.id,
                            action=AuditAction.CHANGE_REQUEST_OPENED,
                            details={"change_request_id": str(change.id)}))  # fmt: skip
    db_session.commit()

    rows = compliance.trail(db_session, project, requirement_id=one.id)
    assert {r.requirement_id for r in rows} == {one.id, None}
    assert any(r.action == AuditAction.CHANGE_REQUEST_OPENED for r in rows)
    assert compliance.trail(db_session, project, requirement_id=uuid.uuid4()) == []
    now = datetime.now(UTC)
    assert compliance.trail(db_session, project, since=now + timedelta(days=1)) == []
    assert compliance.trail(db_session, project, until=now - timedelta(days=1)) == []
    assert len(compliance.trail(db_session, project, since=now - timedelta(days=1),
                                until=now + timedelta(days=1))) == 3  # fmt: skip
