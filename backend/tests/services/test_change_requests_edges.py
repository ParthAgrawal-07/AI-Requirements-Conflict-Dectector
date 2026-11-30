"""Change request service edge paths: status recomputation, proposal edits and drafts, decided
requests, merges outside the baseline and best-effort follow-ups (Parth — US-35, US-12, FR-65,
FR-66, FR-89, FR-98, DR-14)."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.consequences import tasks as consequence_tasks
from app.core.errors import BadRequestError, ConflictError
from app.core.permissions import DefaultRole
from app.models import (
    AuditAction,
    AuditLog,
    CandidatePair,
    ChangeRequest,
    ChangeRequestRevision,
    Finding,
    FindingCategory,
    Notification,
    Project,
    Requirement,
    RequirementState,
    User,
)
from app.models.change_request import APPROVED, CLOSED, DRAFT, MERGED, NEEDS_UPDATE, OPEN
from app.services import analysis_orchestrator
from app.services import change_requests as service
from app.services.access import AccessContext, Scope, build_access_context
from app.services.agreement import AgreementGuard
from tests.analysis_helpers import make_post


@pytest.fixture
def proposer(make_user: Callable[..., User]) -> User:
    return make_user(role=DefaultRole.DEVELOPER)


@pytest.fixture
def ctx(db_session: Session, proposer: User, project: Project) -> AccessContext:
    return build_access_context(db_session, proposer, Scope(project.workspace_id, project.id))


@pytest.fixture
def requirement(db_session: Session, project: Project, user: User) -> Requirement:
    return make_post(db_session, project, user, "Sessions end after 30 minutes.", label="REQ-1",
                     state=RequirementState.APPROVED)  # fmt: skip


def make_cr(
    db: Session, requirement: Requirement, proposer: User, *, status: str = OPEN, **extra: Any
) -> ChangeRequest:
    number = len(list(db.scalars(select(ChangeRequest.id)))) + 1
    fields: dict[str, Any] = {"kind": "modify", "proposed_body": "Sessions end after 15 minutes."}
    fields.update(extra)
    row = ChangeRequest(project_id=requirement.project_id, requirement_id=requirement.id,
                        number=number, proposer_id=proposer.id, base_version=1, reason="Bank",
                        status=status, **fields)  # fmt: skip
    db.add(row)
    db.commit()
    return row


# ── status ──────────────────────────────────────────────────────────────────────────────────
def test_a_decided_request_keeps_its_status(
    db_session: Session, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=CLOSED)
    assert service.refresh_status(db_session, cr) == CLOSED


def test_a_moved_requirement_needs_an_update(
    db_session: Session, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=APPROVED)
    requirement.current_version = 2
    db_session.commit()
    assert service.refresh_status(db_session, cr) == NEEDS_UPDATE
    assert cr.status == NEEDS_UPDATE


def test_opening_a_draft_asks_no_reviewers(
    db_session: Session, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=DRAFT)
    service.on_opened(db_session, cr)
    assert service.versions(db_session, requirement.id)[0].version_no == 1
    from app.services import reviews

    assert reviews.requests_of(db_session, cr.id) == []


def test_a_review_of_a_request_without_a_project_is_not_announced(
    db_session: Session, proposer: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    published: list[object] = []
    monkeypatch.setattr(service.bus, "publish", published.append)
    orphan = ChangeRequest(id=uuid.uuid4(), project_id=uuid.uuid4(), requirement_id=uuid.uuid4(),
                           number=1, proposer_id=proposer.id, status=MERGED, base_version=1)  # fmt: skip
    service.after_review(db_session, orphan, proposer, "approve")
    assert published == []


# ── editing the proposal ────────────────────────────────────────────────────────────────────
def test_a_decided_request_cannot_be_edited(
    db_session: Session, ctx: AccessContext, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=MERGED)
    with pytest.raises(ConflictError) as error:
        service.update_proposal(db_session, ctx, cr, reason="x")
    assert error.value.code == "decided"


@pytest.mark.parametrize(
    ("kind", "body", "code"),
    [
        ("deprecate", "New text.", "unexpected_body"),
        ("modify", "   ", "proposed_body_required"),
        ("modify", " Sessions end after 30 minutes. ", "no_change"),
    ],
)
def test_bad_proposal_text_is_refused(
    db_session: Session,
    ctx: AccessContext,
    requirement: Requirement,
    proposer: User,
    kind: str,
    body: str,
    code: str,
) -> None:
    extra = {"kind": kind, "proposed_body": None if kind == "deprecate" else "Other."}
    cr = make_cr(db_session, requirement, proposer, **extra)
    with pytest.raises(BadRequestError) as error:
        service.update_proposal(db_session, ctx, cr, proposed_body=body)
    assert error.value.code == code


def test_an_edit_that_changes_nothing_is_a_no_op(
    db_session: Session, ctx: AccessContext, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer)
    same = service.update_proposal(db_session, ctx, cr, proposed_body=cr.proposed_body,
                                   reason=" Bank ", rebase=True)  # fmt: skip
    assert same.proposal_revision == 1
    assert db_session.scalar(select(ChangeRequestRevision.id)) is None


def test_opening_a_draft_without_changes(
    db_session: Session,
    ctx: AccessContext,
    requirement: Requirement,
    proposer: User,
    followups: list[tuple[str, list[str]]],
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=DRAFT)
    service.update_proposal(db_session, ctx, cr, open_draft=True)
    assert cr.status in (OPEN, APPROVED) and cr.proposal_revision == 1
    assert followups[-1] == (consequence_tasks.BUILD, [str(cr.id)])


def test_editing_a_draft_keeps_it_a_draft(
    db_session: Session,
    ctx: AccessContext,
    requirement: Requirement,
    proposer: User,
    followups: list[tuple[str, list[str]]],
) -> None:
    cr = make_cr(db_session, requirement, proposer, status=DRAFT)
    service.update_proposal(db_session, ctx, cr, reason=" Clearer ")
    assert (cr.status, cr.reason, cr.proposal_revision) == (DRAFT, "Clearer", 2)
    assert followups == []  # no checks for a draft


# ── closing ─────────────────────────────────────────────────────────────────────────────────
def test_closing_needs_a_reason_and_an_undecided_request(
    db_session: Session, ctx: AccessContext, requirement: Requirement, proposer: User
) -> None:
    cr = make_cr(db_session, requirement, proposer)
    with pytest.raises(BadRequestError) as error:
        service.close(db_session, ctx, cr, "  ")
    assert error.value.code == "reason_required"
    service.withdraw(db_session, ctx, cr)
    with pytest.raises(ConflictError):
        service.close(db_session, ctx, cr, "Too late")


# ── merging ─────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def no_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    """The agreement rules have their own tests; here every merge is allowed."""
    monkeypatch.setattr(AgreementGuard, "unmet", lambda self, cr, accepted_risk=False: [])


@pytest.mark.usefixtures("no_rules")
def test_merging_a_proposed_requirement_leaves_the_baseline_revision(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    user: User,
    proposer: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proposal = make_post(db_session, project, user, "Logs are kept.", label="REQ-2")
    other = make_post(db_session, project, user, "Logs are deleted.", label="REQ-3")
    first, second = CandidatePair.ordered(proposal.id, other.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.7)
    db_session.add(pair)
    db_session.flush()
    finding = Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                      category=FindingCategory.CONFLICTING, rationale="r",
                      original_ai_output={})  # fmt: skip
    db_session.add(finding)
    db_session.commit()
    finding_id = finding.id
    cr = make_cr(db_session, proposal, proposer, proposed_body="Logs are kept for a year.")
    revision = project.baseline_revision

    def finding_removed_meanwhile(run_id: uuid.UUID, send: object) -> None:
        db_session.execute(delete(Finding).where(Finding.id == finding_id))
        db_session.commit()

    monkeypatch.setattr(
        analysis_orchestrator, "dispatch_requirement_run", finding_removed_meanwhile
    )

    merged = service.merge(db_session, ctx, cr)

    assert merged.version == 2 and merged.stale_findings == [finding_id]
    assert project.baseline_revision == revision  # a Proposed requirement is not in it
    assert db_session.get(Finding, finding_id) is None


@pytest.mark.usefixtures("no_rules")
def test_a_failed_merge_notification_is_rolled_back_not_raised(
    db_session: Session,
    ctx: AccessContext,
    requirement: Requirement,
    proposer: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.notifications.service import NotificationService

    def refuse(*_a: object, **_k: object) -> None:
        raise RuntimeError("inbox down")

    monkeypatch.setattr(NotificationService, "notify", refuse)
    cr = make_cr(db_session, requirement, proposer)

    merged = service.merge(db_session, ctx, cr)

    assert merged.change_request.status == MERGED
    assert db_session.scalar(select(Notification.id)) is None
    assert db_session.scalar(
        select(AuditLog.id).where(AuditLog.action == AuditAction.CHANGE_REQUEST_MERGED)
    )
