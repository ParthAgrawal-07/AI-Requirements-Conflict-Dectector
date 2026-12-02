"""Findings, read side (Keval — US-07, FR-13, FR-14, NFR-17).

Lists and loads a project's findings with everything the finding card needs: the requirements
involved (with their source section, or the post they came from), so every flag can be judged
without leaving the card. Stale findings (US-34, Sprint 4) are history and not listed.

Reviewing findings (confirm, dismiss, merge, reclassify) is US-10, Sprint 3.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from app.core.errors import NotFoundError
from app.models import (
    AnalysisRun,
    AuditAction,
    AuditLog,
    CandidatePair,
    Finding,
    FindingCategory,
    FindingStatus,
    Project,
    Requirement,
    Severity,
    User,
)
from app.services import analytics
from app.services.access import AccessContext, Scope, register_scope_resolver


@dataclass(frozen=True)
class FindingView:
    finding: Finding
    requirements: list[Requirement]  # A then B for a pair; the one requirement otherwise
    confidence_threshold: float

    @property
    def low_confidence(self) -> bool:
        return self.finding.confidence < self.confidence_threshold


def _involved(db: Session, findings: list[Finding]) -> dict[uuid.UUID, list[Requirement]]:
    pair_ids = [f.candidate_pair_id for f in findings if f.candidate_pair_id]
    project_ids = {f.project_id for f in findings}
    a, b = aliased(Requirement), aliased(Requirement)
    pairs = {
        pair.id: pair
        for pair in db.scalars(
            select(CandidatePair)
            .join(a, a.id == CandidatePair.requirement_a_id)
            .join(b, b.id == CandidatePair.requirement_b_id)
            .where(
                CandidatePair.id.in_(pair_ids),
                a.project_id.in_(project_ids),
                a.project_id == b.project_id,
            )
        )
    }
    wanted = {f.requirement_id for f in findings if f.requirement_id}
    for pair in pairs.values():
        wanted.update((pair.requirement_a_id, pair.requirement_b_id))
    by_id = {
        r.id: r
        for r in db.scalars(
            select(Requirement).where(
                Requirement.id.in_(wanted), Requirement.project_id.in_(project_ids)
            )
        )
    }
    involved: dict[uuid.UUID, list[Requirement]] = {}
    for finding in findings:
        if finding.candidate_pair_id:
            subject = pairs.get(finding.candidate_pair_id)
            ids = [subject.requirement_a_id, subject.requirement_b_id] if subject else []
            if not subject or any(
                i not in by_id or by_id[i].project_id != finding.project_id for i in ids
            ):
                raise NotFoundError("Finding requirements not found")
        else:
            ids = [finding.requirement_id] if finding.requirement_id else []
        involved[finding.id] = [
            by_id[i] for i in ids if i in by_id and by_id[i].project_id == finding.project_id
        ]
    return involved


# Severity is stored as text: rank it explicitly so High sorts before Medium and Low.
_SEVERITY_RANK = case(
    (Finding.severity == Severity.HIGH, 0),
    (Finding.severity == Severity.MEDIUM, 1),
    (Finding.severity == Severity.LOW, 2),
    else_=3,
)
_ORDER = {
    "confidence": (Finding.confidence.desc(), Finding.created_at, Finding.id),
    "severity": (_SEVERITY_RANK, Finding.confidence.desc(), Finding.created_at, Finding.id),
}


def list_findings(
    db: Session,
    project: Project,
    *,
    category: FindingCategory | None = None,
    status: FindingStatus | None = None,
    requirement_id: uuid.UUID | None = None,
    low_confidence: bool | None = None,
    sources: list[str] | None = None,
    severity: Severity | None = None,
    include_dismissed: bool = False,
    about: analytics.Filters | None = None,
    sort: str = "confidence",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[FindingView], int]:
    """A page of the project's live findings and the total: most confident first, or (Keval,
    US-08) most severe first. Dismissed findings are hidden unless asked for (US-15) — by
    ``include_dismissed`` or by filtering on the dismissed status — and stay restorable."""
    conditions = [Finding.project_id == project.id, ~Finding.is_stale]
    if category is not None:
        conditions.append(Finding.category == category)
    if status is not None:
        conditions.append(Finding.status == status)
    elif not include_dismissed:
        conditions.append(Finding.status != FindingStatus.DISMISSED)
    if severity is not None:  # US-13 drill-down
        conditions.append(Finding.severity == severity)
    if about is not None and about.any:  # a filtered dashboard card's drill-down (B16)
        conditions.append(
            analytics.findings_about(analytics.matching_requirements(project.id, about))
        )
    if low_confidence is True:
        conditions.append(Finding.confidence < project.confidence_threshold)
    elif low_confidence is False:
        conditions.append(Finding.confidence >= project.confidence_threshold)
    if sources:
        conditions.append(Finding.source.in_(sources))
    if requirement_id is not None:
        pair = aliased(CandidatePair)
        conditions.append(
            or_(
                Finding.requirement_id == requirement_id,
                Finding.candidate_pair_id.in_(
                    select(pair.id).where(
                        or_(
                            pair.requirement_a_id == requirement_id,
                            pair.requirement_b_id == requirement_id,
                        )
                    )
                ),
            )
        )
    total = db.scalar(select(func.count(Finding.id)).where(*conditions)) or 0
    rows = list(
        db.scalars(
            select(Finding)
            .options(selectinload(Finding.clarification))
            .where(*conditions)
            .order_by(*_ORDER.get(sort, _ORDER["confidence"]))
            .limit(limit)
            .offset(offset)
        )
    )
    # Keep strict individual lookup semantics while isolating corrupt rows in a page.
    try:
        involved = _involved(db, rows)
    except NotFoundError:
        involved = {}
        for finding in rows:
            try:
                involved.update(_involved(db, [finding]))
            except NotFoundError:
                continue
    views = [
        FindingView(f, involved[f.id], project.confidence_threshold)
        for f in rows
        if f.id in involved
    ]
    return views, total


def run_findings(
    db: Session, ctx: AccessContext, run_id: uuid.UUID
) -> tuple[AnalysisRun, list[FindingView]]:
    """One analysis run of the caller's project and its current findings, as finding cards
    (US-31: the result card's data). A run of another project is not found."""
    run = db.scalar(
        select(AnalysisRun).where(
            AnalysisRun.id == run_id, AnalysisRun.project_id == ctx.project_id
        )
    )
    project = db.get(Project, run.project_id) if run is not None else None
    if run is None or project is None:
        raise NotFoundError("Analysis run not found")
    findings = list(
        db.scalars(
            select(Finding)
            .where(Finding.analysis_run_id == run.id, Finding.is_stale.is_(False))
            .order_by(Finding.confidence.desc(), Finding.created_at, Finding.id)
        )
    )
    return run, views_of(db, project, findings)


def views_of(db: Session, project: Project, findings: list[Finding]) -> list[FindingView]:
    """Finding cards for findings already loaded (e.g. one run's, US-31)."""
    involved = _involved(db, findings)
    return [FindingView(f, involved[f.id], project.confidence_threshold) for f in findings]


def get_finding(
    db: Session, finding_id: uuid.UUID, viewer: User, workspace_id: uuid.UUID
) -> FindingView:
    """One finding. Opening a finding about a protected requirement is audited (NFR-13)."""
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found")
    project = db.get(Project, finding.project_id)
    if project is None:
        raise NotFoundError("Finding not found")
    requirements = _involved(db, [finding])[finding.id]
    for requirement in requirements:
        if requirement.is_protected:
            db.add(
                AuditLog(
                    workspace_id=workspace_id,
                    actor_id=viewer.id,
                    finding_id=finding.id,
                    requirement_id=requirement.id,
                    action=AuditAction.VIEWED_PROTECTED,
                )
            )
    db.commit()
    return FindingView(finding, requirements, project.confidence_threshold)


def _finding_scope(db: Session, finding_id: uuid.UUID) -> Scope | None:
    row = db.execute(
        select(Project.workspace_id, Project.id)
        .join(Finding, Finding.project_id == Project.id)
        .where(Finding.id == finding_id)
    ).first()
    return None if row is None else Scope(row[0], row[1])


register_scope_resolver("finding_id", _finding_scope)


def involved_requirements(db: Session, finding: Finding) -> list[Requirement]:
    """Requirements addressed by one finding (US-09)."""
    return _involved(db, [finding]).get(finding.id, [])
