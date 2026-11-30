"""Timeline edge paths: every builder's branches, kind filters and unknown values (Dhavni — US-42,
FR-72, DR-06, DR-08; Madhav — US-53)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    AuditAction,
    AuditLog,
    Baseline,
    BaselineItem,
    CandidatePair,
    ChangeRequest,
    Clarification,
    Document,
    DocumentFormat,
    Finding,
    FindingCategory,
    FindingReview,
    FindingStatus,
    Issue,
    IssueRequirement,
    Project,
    Requirement,
    RequirementLink,
    RequirementOrigin,
    RequirementState,
    RequirementTransition,
    RequirementVersion,
    Review,
    User,
    Vote,
)
from app.services import timeline as service
from app.services.timeline import timeline
from tests.analysis_helpers import make_post


def titles(entries: list[service.Entry]) -> set[tuple[str, str]]:
    return {(e.kind, e.title) for e in entries}


@pytest.mark.unit
def test_a_requirement_without_a_label_is_named_by_its_id() -> None:
    requirement = Requirement(id=uuid.UUID(int=0xABCDEF12 << 96), body="x")
    assert service._label(None) == "a requirement"
    assert service._label(requirement) == "requirement abcdef12"


def test_an_extracted_requirement_and_its_later_versions(
    db_session: Session, project: Project, user: User
) -> None:
    document = Document(workspace_id=project.workspace_id, project_id=project.id,
                        uploaded_by=user.id, filename="spec.pdf", format=DocumentFormat.PDF,
                        size_bytes=1, sha256="1" * 64, storage_path="x")  # fmt: skip
    db_session.add(document)
    db_session.flush()
    requirement = Requirement(project_id=project.id, document_id=document.id, body="Text.",
                              origin=RequirementOrigin.DOCUMENT, current_version=3)  # fmt: skip
    db_session.add(requirement)
    db_session.flush()
    cr = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=1,
                       proposer_id=user.id, base_version=2, proposed_body="New.", reason="r")  # fmt: skip
    db_session.add(cr)
    db_session.flush()
    db_session.add_all(
        [
            RequirementVersion(
                requirement_id=requirement.id,
                version_no=1,
                body_snapshot="Text.",
                changed_by=user.id,
            ),  # fmt: skip
            RequirementVersion(
                requirement_id=requirement.id,
                version_no=2,
                body_snapshot="Two.",
                changed_by=user.id,
            ),  # fmt: skip
            RequirementVersion(
                requirement_id=requirement.id,
                version_no=3,
                body_snapshot="New.",
                changed_by=user.id,
                change_request_id=cr.id,
            ),  # fmt: skip
            AnalysisRun(
                project_id=project.id,
                scope=AnalysisScope.DOCUMENT,
                subject_id=document.id,
                status=AnalysisRunStatus.WAITING_BUDGET,
            ),  # fmt: skip
            AnalysisRun(
                project_id=project.id,
                scope=AnalysisScope.REQUIREMENT,
                subject_id=requirement.id,
                status=AnalysisRunStatus.FAILED,
                error_message="boom",
            ),  # fmt: skip
        ]
    )
    db_session.commit()

    entries = timeline(db_session, requirement, kinds=("post", "version", "analysis"))

    assert titles(entries) == {
        ("post", "Extracted from spec.pdf"),
        ("version", "Version 2 saved"),
        ("analysis", "Document analysis waiting for the LLM budget"),
        ("analysis", "Analysis failed"),
    }
    failed = next(e for e in entries if e.title == "Analysis failed")
    assert failed.detail == "boom" and failed.link_type == "run"
    assert all(e.actor_name == "Test User" for e in entries if e.actor_id)


def test_an_extracted_requirement_whose_document_is_missing(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Body.")
    requirement.origin = RequirementOrigin.DOCUMENT
    requirement.document_id = uuid.uuid4()  # not flushed: only the builder reads it
    real_get = db_session.get

    def get(model: object, ident: object, **kw: object) -> object:
        return None if model is Document else real_get(model, ident, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(db_session, "get", get)
    entries = service._versions(db_session, requirement)
    assert [e.title for e in entries] == ["Extracted from a document"]


def test_a_posted_requirement_without_a_document_is_posted(
    db_session: Session, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Body.")
    requirement.origin = RequirementOrigin.DOCUMENT  # an origin without a document id
    entries = service._versions(db_session, requirement)
    assert entries[0].title.endswith("was posted")


def test_findings_reviews_and_clarifications(
    db_session: Session,
    project: Project,
    user: User,
    make_requirement: Callable[..., Requirement],
) -> None:
    mine = make_requirement("Sessions end after 5 minutes.", source_req_id="REQ-1")
    other = make_requirement("Sessions end after 30 minutes.", source_req_id="REQ-2")
    first, second = CandidatePair.ordered(mine.id, other.id)
    pair = CandidatePair(requirement_a_id=first, requirement_b_id=second, similarity_score=0.9)
    db_session.add(pair)
    db_session.flush()
    on_pair = Finding(project_id=project.id, candidate_pair_id=pair.id, confidence=0.9,
                      category=FindingCategory.CONFLICTING, rationale="r",
                      original_ai_output={}, source="rule", rule_id="R1")  # fmt: skip
    single = Finding(project_id=project.id, requirement_id=mine.id, confidence=0.9,
                     category=FindingCategory.AMBIGUOUS, rationale="r", original_ai_output={},
                     source="person")  # fmt: skip
    db_session.add_all([on_pair, single])
    db_session.flush()
    now = datetime.now(UTC)
    db_session.add_all(
        [
            FindingReview(
                finding_id=on_pair.id,
                actor_id=user.id,
                action="dismiss",
                from_status=FindingStatus.FLAGGED,
                to_status=FindingStatus.DISMISSED,
                from_category=FindingCategory.CONFLICTING,
                to_category=FindingCategory.CONFLICTING,
                reason="Agreed",
            ),  # fmt: skip
            FindingReview(
                finding_id=single.id,
                actor_id=user.id,
                action="escalate",
                from_status=FindingStatus.FLAGGED,
                to_status=FindingStatus.FLAGGED,
                from_category=FindingCategory.AMBIGUOUS,
                to_category=FindingCategory.AMBIGUOUS,
            ),  # fmt: skip
            Clarification(finding_id=on_pair.id, question="Which one?"),
            Clarification(
                finding_id=single.id,
                question="What?",
                resolved_at=now,
                resolved_by=user.id,
                resolution="This.",
            ),  # fmt: skip
        ]
    )
    db_session.commit()

    for subject, label in ((mine, "REQ-2"), (other, "REQ-1")):
        found = titles(timeline(db_session, subject, kinds=("finding", "review", "clarification")))
        assert ("finding", f"Conflicting found with {label} by a rule check") in found
        assert ("review", f"The conflicting finding with {label} was dismissed") in found
    entries = timeline(db_session, mine, kinds=("finding", "review", "clarification"))
    found = titles(entries)
    assert ("finding", "Ambiguous found by a person") in found
    assert ("review", "The ambiguous finding was escalated") in found
    clarifications = [e.title for e in entries if e.kind == "clarification"]
    assert sorted(clarifications) == [
        "A clarification question was asked",
        "A clarification question was asked",
        "The clarification question was answered",
    ]


def test_a_pair_whose_other_requirement_is_gone_has_no_name(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Body.")
    pair = CandidatePair(requirement_a_id=uuid.uuid4(), requirement_b_id=requirement.id,
                         similarity_score=0.5)  # fmt: skip
    finding = Finding(project_id=project.id, category=FindingCategory.DUPLICATE, confidence=1,
                      rationale="r", original_ai_output={})  # fmt: skip

    class Rows:
        def all(self) -> list[tuple[Finding, CandidatePair]]:
            return [(finding, pair)]

    monkeypatch.setattr(db_session, "execute", lambda *_a, **_k: Rows())
    monkeypatch.setattr(db_session, "scalars", lambda *_a, **_k: iter([]))
    assert service._findings(db_session, requirement) == [(finding, None)]


def test_a_requirement_without_findings_skips_their_reviews(
    db_session: Session, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Body.")
    assert service._finding_entries(db_session, requirement) == []
    assert service._change_requests(db_session, requirement) == []
    assert service._links(db_session, requirement) == []


def test_issues_change_requests_and_reviews(
    db_session: Session, project: Project, user: User, make_user: Callable[..., User]
) -> None:
    reviewer = make_user()
    requirement = make_post(db_session, project, user, "Body.", label="REQ-9")
    now = datetime.now(UTC)
    auto = Issue(project_id=project.id, number=1, title="t", auto=True, closed_at=now,
                 closed_by=user.id, close_reason="finding_resolved", status="closed")  # fmt: skip
    manual = Issue(project_id=project.id, number=2, title="t", author_id=user.id, closed_at=now)  # fmt: skip
    deprecate = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=3,
                              proposer_id=user.id, base_version=1, kind="deprecate",
                              reason="Old", merged_at=now, merged_by=user.id,
                              merged_version=1, status="merged")  # fmt: skip
    rejected = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=4,
                             proposer_id=user.id, base_version=1, proposed_body="New.",
                             reason="r", closed_at=now, closed_by=user.id,
                             close_reason="No", status="closed")  # fmt: skip
    still_open = ChangeRequest(project_id=project.id, requirement_id=requirement.id, number=5,
                               proposer_id=user.id, base_version=1, proposed_body="Newer.",
                               reason="r")  # fmt: skip
    db_session.add_all([auto, manual, deprecate, rejected, still_open])
    db_session.flush()
    db_session.add_all(
        [
            IssueRequirement(issue_id=auto.id, requirement_id=requirement.id),
            IssueRequirement(issue_id=manual.id, requirement_id=requirement.id),
            Review(
                change_request_id=rejected.id,
                reviewer_id=reviewer.id,
                decision="approve",
                rationale="Fine",
                proposal_revision=1,
                reviewed_base_version=1,
            ),  # fmt: skip
            Review(
                change_request_id=rejected.id,
                reviewer_id=user.id,
                decision="comment",
                proposal_revision=1,
                reviewed_base_version=1,
            ),  # fmt: skip
        ]
    )
    db_session.commit()

    entries = timeline(
        db_session, requirement, kinds=("issue", "change_request", "merge", "review")
    )
    found = titles(entries)

    assert {
        ("issue", "ISS-1 opened automatically"),
        ("issue", "ISS-1 closed"),
        ("issue", "ISS-2 opened"),
        ("issue", "ISS-2 closed"),
        ("change_request", "RCR-3 opened, proposing deprecating it"),
        ("merge", "RCR-3 merged"),
        ("change_request", "RCR-4 opened, proposing a change"),
        ("change_request", "RCR-4 closed without merging"),
        ("review", "Reviewer approved RCR-4"),
        ("review", "Reviewer commented on RCR-4"),
        ("change_request", "RCR-5 opened, proposing a change"),
    } == found
    details = {e.title: e.detail for e in entries}
    assert details["ISS-1 closed"] == "finding resolved"
    assert details["ISS-2 closed"] is None
    assert details["RCR-4 closed without merging"] == "No"
    assert entries == sorted(entries, key=lambda e: (e.at, e.kind, e.title), reverse=True)


def test_owners_baselines_votes_and_links(
    db_session: Session,
    project: Project,
    user: User,
    make_user: Callable[..., User],
) -> None:
    requirement = make_post(db_session, project, user, "Body.", label="REQ-5")
    other = make_post(db_session, project, user, "Other.")
    voter = make_user()
    baseline = Baseline(project_id=project.id, label="v1", baseline_revision=1,
                        requirement_count=1, created_by=user.id)  # fmt: skip
    db_session.add(baseline)
    db_session.flush()
    db_session.add_all(
        [
            AuditLog(
                workspace_id=project.workspace_id,
                actor_id=user.id,
                requirement_id=requirement.id,
                action=AuditAction.OWNER_CHANGED,
                details={"after": str(voter.id)},
            ),  # fmt: skip
            AuditLog(
                workspace_id=project.workspace_id,
                actor_id=user.id,
                requirement_id=requirement.id,
                action=AuditAction.OWNER_CHANGED,
                details={"after": None},
            ),  # fmt: skip
            AuditLog(
                workspace_id=project.workspace_id,
                actor_id=user.id,
                requirement_id=requirement.id,
                action=AuditAction.OWNER_CHANGED,
                details=None,
            ),  # fmt: skip
            BaselineItem(
                baseline_id=baseline.id,
                requirement_id=requirement.id,
                version_no=1,
                label="REQ-5",
                state="Approved",
                body="Body.",
            ),  # fmt: skip
            Vote(
                project_id=project.id,
                subject_type="requirement",
                subject_id=requirement.id,
                user_id=voter.id,
                stance="support",
                reason="Yes",
            ),  # fmt: skip
            Vote(
                project_id=project.id,
                subject_type="requirement",
                subject_id=requirement.id,
                user_id=user.id,
                stance="oppose",
            ),  # fmt: skip
            RequirementLink(
                project_id=project.id,
                source_id=requirement.id,
                target_id=other.id,
                kind="depends_on",
                created_by=user.id,
                note="Needs it",
            ),  # fmt: skip
            RequirementLink(
                project_id=project.id,
                source_id=other.id,
                target_id=requirement.id,
                kind="related_to",
                created_by=user.id,
            ),  # fmt: skip
        ]
    )
    db_session.commit()

    entries = timeline(db_session, requirement, kinds=("owner", "baseline", "vote", "link"),
                       newest_first=False)  # fmt: skip
    found = titles(entries)

    other_label = f"requirement {str(other.id)[:8]}"
    assert {
        ("owner", "Test User became the owner"),
        ("owner", "The owner was removed"),
        ("baseline", "Frozen in baseline v1 at version 1"),
        ("vote", "Supports it"),
        ("vote", "Opposes it"),
        ("link", f"Linked: REQ-5 depends on {other_label}"),
        ("link", f"Linked: {other_label} is related to REQ-5"),
    } == found
    assert [e.title for e in entries if e.kind == "owner"].count("The owner was removed") == 2
    links = {e.title: e.link_id for e in entries if e.kind == "link"}
    assert set(links.values()) == {other.id}
    assert entries == sorted(entries, key=lambda e: (e.at, e.kind, e.title))


def test_a_kind_filter_skips_the_other_builders(
    db_session: Session, project: Project, user: User
) -> None:
    requirement = make_post(db_session, project, user, "Body.")
    db_session.add(
        RequirementTransition(
            requirement_id=requirement.id,
            from_state=RequirementState.PROPOSED,
            to_state=RequirementState.UNDER_REVIEW,
            version=1,
            actor_id=user.id,
            accepted_risk=True,
            created_at=datetime.now(UTC) - timedelta(seconds=1),
        )  # fmt: skip
    )
    db_session.commit()

    assert titles(timeline(db_session, requirement, kinds=["state"])) == {
        ("state", "Moved from Proposed to Under Review with an accepted risk")
    }
    # A builder with several kinds keeps only the wanted ones.
    assert titles(timeline(db_session, requirement, kinds=["version"])) == set()
    assert timeline(db_session, requirement, kinds=["comment"]) == []
