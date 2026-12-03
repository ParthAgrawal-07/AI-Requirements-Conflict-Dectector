"""Analysis orchestration (Parth — US-05 enabler, US-03; design update §3.1; gap G1).

After extraction (``documents.process``) a document goes through:

    embed  →  candidate pairs  →  classify each pending pair  ┐
                               →  check each requirement      ┴→  run done

1. ``analysis.run_document`` embeds the document (Heet) — allowed in Setup, it costs nothing — and
   stops there while the project is in **Setup** (ContextGate, FR-103). When the project becomes
   active, ``analyse_project`` runs every done document.
2. It opens an :class:`~app.models.AnalysisRun`, generates candidate pairs (Heet) and fans out one
   task per **group** of pending pairs that share a requirement — one LLM call for the requirement
   against all its neighbours (NFR-28, ``app.classification.grouping``) — and one per requirement
   still to check, each carrying the run id.
3. Each task classifies its item (Keval) and then *counts* it on the run in one atomic UPDATE:
   ``pairs_done`` / ``pairs_failed`` and ``checks_done`` / ``checks_failed``. The task that brings
   the counts to their totals closes the run and announces ``analysis.completed`` with the numbers.
   A failed pair stays visible as failed (G1); a run "done with 2 failed pairs" says so.
4. An exhausted LLM budget parks the run as ``waiting_budget`` (the item stays pending). Celery
   beat runs :func:`resume_waiting` every few minutes: once the project has budget again (a new
   month, or a manager raised the cap) the run resumes with only what is still pending.
   No LLM configured: the run ends after candidates, saying so.
5. When a run closes (or parks for budget) ``analysis.after_run`` does the follow-ups outside the
   classification tasks: the live-map delta (Dhavni, US-14) and — added by later stages — the
   result card and clarification questions.

**Posted requirements** (US-31, Sprint 3) take the same path with ``scope = requirement``: the post
creates a *queued* run in its own transaction (:func:`queue_requirement_run`), and
``analysis.run_requirement`` embeds the requirement, pairs it with its neighbours in the baseline
and open proposals (Heet, ``app.embeddings.incremental``) and fans out exactly as above.

Every step is idempotent: re-running a document skips unchanged pairs and requirements (G1), so a
task delivered twice, or a re-run after a crash, never pays twice or duplicates findings.
Tasks are sent by name so this module never imports the model or parsing stacks at import time.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import Row, or_, select, update
from sqlalchemy.orm import Session

from app.classification.grouping import PairGroup, plan_groups
from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.embeddings.nli import rank_pairs
from app.models import (
    AnalysisRun,
    AnalysisRunStatus,
    AnalysisScope,
    CandidatePair,
    ClassificationStatus,
    Document,
    DocumentStatus,
    Project,
    ProjectStatus,
    Requirement,
    RequirementState,
)
from app.models.analysis import AnalysisWorkItem
from app.realtime import bus
from app.realtime.events import analysis_completed

if TYPE_CHECKING:
    from app.classification.budget import BudgetGuard
    from app.embeddings.model import Embedder

logger = logging.getLogger(__name__)

Dispatch = Callable[[str, list[str]], bool | None]
WorkKind = Literal["pair", "check"]
Outcome = Literal["done", "failed", "budget"]

RUN_DOCUMENT = "analysis.run_document"
RUN_REQUIREMENT = "analysis.run_requirement"
CLASSIFY_PAIR = "analysis.classify_pair"
CLASSIFY_GROUP = "analysis.classify_group"
CHECK_REQUIREMENT = "analysis.check_requirement"
AFTER_RUN = "analysis.after_run"
CLARIFY_RUN = "clarifications.generate_for_run"
CLOSED = "closed"
PARKED = "parked"
NOT_ANALYSED = (RequirementState.REJECTED, RequirementState.DEPRECATED)
DELIVERY_LEASE = timedelta(minutes=25)
NO_LLM = "No LLM is configured: candidate pairs were found but not classified."


def send(name: str, args: list[str]) -> bool:
    """Queue by name and report if the broker could not accept the task."""
    try:
        celery_app.send_task(name, args=args, retry=False)
    except Exception:
        logger.warning("Could not queue %s %s", name, args, exc_info=True)
        return False
    return True


def dispatch_document(document_id: uuid.UUID, dispatch: Dispatch = send) -> None:
    dispatch(RUN_DOCUMENT, [str(document_id)])


def analyse_project(db: Session, project_id: uuid.UUID, dispatch: Dispatch = send) -> int:
    """Queue the analysis of every processed document of a project, and of every requirement
    posted while it was in Setup (e.g. when it becomes active). Returns how many were queued."""
    documents = list(
        db.scalars(
            select(Document.id)
            .where(Document.project_id == project_id, Document.status == DocumentStatus.DONE)
            .order_by(Document.created_at)
        )
    )
    for document_id in documents:
        dispatch_document(document_id, dispatch)
    queued = list(
        db.scalars(
            select(AnalysisRun.id)
            .where(
                AnalysisRun.project_id == project_id,
                AnalysisRun.scope == AnalysisScope.REQUIREMENT,
                AnalysisRun.status == AnalysisRunStatus.QUEUED,
            )
            .order_by(AnalysisRun.created_at)
        )
    )
    for run_id in queued:
        dispatch_requirement_run(run_id, dispatch)
    return len(documents) + len(queued)


def queue_requirement_run(db: Session, requirement: Requirement) -> AnalysisRun:
    """A queued run for a posted (or changed) requirement, **in the caller's transaction** — the
    post, its message and its run commit together (US-31). Dispatch it after the commit with
    :func:`dispatch_requirement_run`."""
    run = AnalysisRun(
        project_id=requirement.project_id,
        scope=AnalysisScope.REQUIREMENT,
        subject_id=requirement.id,
        status=AnalysisRunStatus.QUEUED,
    )
    db.add(run)
    db.flush()
    return run


def dispatch_requirement_run(run_id: uuid.UUID, dispatch: Dispatch = send) -> None:
    dispatch(RUN_REQUIREMENT, [str(run_id)])


def start_requirement_run(
    db: Session,
    run_id: uuid.UUID,
    *,
    llm_configured: bool,
    embedder: "Embedder",
    dispatch: Dispatch = send,
) -> AnalysisRun | None:
    """Embed the run's requirement, pair it with its neighbours and fan out. ``None`` when the run
    is gone or not queued (a duplicate delivery); the run stays queued while the project is in
    Setup and starts when it is activated (:func:`analyse_project`)."""
    from app.embeddings.incremental import candidates_for_requirement

    run = db.scalar(select(AnalysisRun).where(AnalysisRun.id == run_id).with_for_update())
    if run is None or run.status is not AnalysisRunStatus.QUEUED:
        db.rollback()
        return None
    project = db.get(Project, run.project_id)
    requirement = db.get(Requirement, run.subject_id)
    if project is None or requirement is None:
        db.rollback()
        return None
    if project.status is not ProjectStatus.ACTIVE:
        db.rollback()
        logger.info("Analysis of requirement %s waits: the project is not active", requirement.id)
        return None
    run.status = AnalysisRunStatus.RUNNING  # claims the run before the slow part
    run.started_at = datetime.now(UTC)
    db.commit()

    try:
        candidates = candidates_for_requirement(db, requirement, embedder)
        needs_check = (
            requirement.state not in NOT_ANALYSED
            and requirement.single_checked_version != requirement.current_version
        )
        run.pairs_total = len(candidates.pending)
        run.checks_total = 1 if needs_check else 0
        _save_work(
            db,
            run,
            candidates.pending,
            [requirement.id] if needs_check else [],
            rank=llm_configured,
        )
    except Exception:
        # Hand the claim back, or the run stays RUNNING with nothing dispatched and neither a
        # redelivery, activation nor the budget sweep would ever pick it up again.
        db.rollback()
        db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.id == run_id, AnalysisRun.status == AnalysisRunStatus.RUNNING)
            .values(status=AnalysisRunStatus.QUEUED, started_at=None)
        )
        db.commit()
        raise
    _fan_out(
        db,
        run,
        has_work=bool(candidates.pending or needs_check),
        llm_configured=llm_configured,
        dispatch=dispatch,
    )
    return run


def start_document_run(
    db: Session, document_id: uuid.UUID, *, llm_configured: bool, dispatch: Dispatch = send
) -> AnalysisRun | None:
    """Candidates for a processed (and embedded) document, then fan out. ``None`` while the
    project is in Setup or the document is gone."""
    from app.embeddings.candidates import generate_candidates

    document = db.get(Document, document_id)
    if document is None or document.status is not DocumentStatus.DONE:
        return None
    project = db.get(Project, document.project_id)
    if project is None or project.status is not ProjectStatus.ACTIVE:
        logger.info("Analysis of %s waits: the project is not active", document_id)
        return None

    requirement_ids = list(
        db.scalars(
            select(Requirement.id)
            .where(Requirement.document_id == document.id, Requirement.state.not_in(NOT_ANALYSED))
            .order_by(Requirement.order_index)
        )
    )
    candidates = generate_candidates(db, project.id, requirement_ids=requirement_ids)
    to_check = list(
        db.scalars(
            select(Requirement.id).where(
                Requirement.id.in_(requirement_ids),
                Requirement.single_checked_version.is_distinct_from(Requirement.current_version),
            )
        )
    )
    run = AnalysisRun(
        project_id=project.id,
        scope=AnalysisScope.DOCUMENT,
        subject_id=document.id,
        status=AnalysisRunStatus.RUNNING,
        pairs_total=len(candidates.pending),
        checks_total=len(to_check),
        started_at=datetime.now(UTC),
    )
    db.add(run)
    _save_work(db, run, candidates.pending, to_check, rank=llm_configured)
    _fan_out(
        db,
        run,
        has_work=bool(candidates.pending or to_check),
        llm_configured=llm_configured,
        dispatch=dispatch,
    )
    return run


def _save_work(
    db: Session,
    run: AnalysisRun,
    pair_ids: list[uuid.UUID],
    requirement_ids: list[uuid.UUID],
    *,
    rank: bool,
) -> None:
    """Store the run's work items. With ``rank``, pairs get a dispatch priority from the NLI
    cross-encoder (ADR-38) when one is configured; without one they keep the old order."""
    db.flush()
    ranked = rank_pairs(db, pair_ids) if rank else None
    priority = {pair_id: i for i, pair_id in enumerate(ranked or [])}
    db.add_all(
        AnalysisWorkItem(
            run_id=run.id, kind="pair", subject_id=pair_id, priority=priority.get(pair_id)
        )
        for pair_id in pair_ids
    )
    db.add_all(
        AnalysisWorkItem(run_id=run.id, kind="check", subject_id=requirement_id)
        for requirement_id in requirement_ids
    )
    db.commit()


def _fan_out(
    db: Session,
    run: AnalysisRun,
    *,
    has_work: bool,
    llm_configured: bool,
    dispatch: Dispatch,
) -> None:
    if not llm_configured or not has_work:
        _close(db, run, error=NO_LLM if not llm_configured and has_work else None)
        return
    dispatch_due_work(db, dispatch=dispatch, run_id=run.id)


def _reset_work_leases(
    db: Session,
    run_id: uuid.UUID,
    kind: WorkKind,
    subject_ids: list[uuid.UUID],
    lease_until: datetime,
) -> None:
    """Keep failed broker deliveries due soon without overwriting a concurrent resume."""
    if not subject_ids:
        return
    db.execute(
        update(AnalysisWorkItem)
        .where(
            AnalysisWorkItem.run_id == run_id,
            AnalysisWorkItem.kind == kind,
            AnalysisWorkItem.subject_id.in_(subject_ids),
            AnalysisWorkItem.next_dispatch_at == lease_until,
            AnalysisWorkItem.outcome.is_(None),
        )
        .values(next_dispatch_at=None)
    )


def pair_groups(
    db: Session, pair_ids: list[uuid.UUID], max_size: int
) -> list[PairGroup[uuid.UUID, uuid.UUID]]:
    """The pairs as one-vs-many groups (``app.classification.grouping``), in the order given."""
    ends = {
        row.id: (row.requirement_a_id, row.requirement_b_id)
        for row in db.execute(
            select(
                CandidatePair.id, CandidatePair.requirement_a_id, CandidatePair.requirement_b_id
            ).where(CandidatePair.id.in_(pair_ids))
        )
    }
    return plan_groups(
        [(pair_id, *ends[pair_id]) for pair_id in pair_ids if pair_id in ends], max_size
    )


def dispatch_due_work(
    db: Session, *, dispatch: Dispatch = send, run_id: uuid.UUID | None = None
) -> int:
    """Lease due deliveries in PostgreSQL before contacting the broker (US-03)."""
    now = datetime.now(UTC)
    lease_until = now + DELIVERY_LEASE
    query = (
        select(AnalysisWorkItem)
        .join(AnalysisRun, AnalysisWorkItem.run_id == AnalysisRun.id)
        .where(
            AnalysisRun.status == AnalysisRunStatus.RUNNING,
            AnalysisWorkItem.outcome.is_(None),
            or_(
                AnalysisWorkItem.next_dispatch_at.is_(None),
                AnalysisWorkItem.next_dispatch_at <= now,
            ),
        )
        .order_by(
            AnalysisRun.created_at,
            AnalysisWorkItem.kind.desc(),
            AnalysisWorkItem.priority.asc().nulls_last(),
            AnalysisWorkItem.subject_id,
        )
        .with_for_update(of=AnalysisWorkItem, skip_locked=True)
        .execution_options(populate_existing=True)
    )
    query = query.limit(500) if run_id is None else query.where(AnalysisWorkItem.run_id == run_id)
    items = list(db.scalars(query))
    for item in items:
        item.next_dispatch_at = lease_until
    db.commit()

    sent = 0
    size = get_settings().llm_pair_group_size
    pair_items = [item for item in items if item.kind == "pair"]
    check_items = [item for item in items if item.kind == "check"]

    if size == 1:
        for item in pair_items:
            if dispatch(CLASSIFY_PAIR, [str(item.run_id), str(item.subject_id)]) is False:
                _reset_work_leases(db, item.run_id, "pair", [item.subject_id], lease_until)
            else:
                sent += 1
    else:
        by_run: dict[uuid.UUID, list[uuid.UUID]] = {}
        for item in pair_items:
            by_run.setdefault(item.run_id, []).append(item.subject_id)
        ranked_runs = {item.run_id for item in pair_items if item.priority is not None}
        for current_run_id, pair_ids in by_run.items():
            groups = pair_groups(db, pair_ids, size)
            if current_run_id in ranked_runs:
                # Groups form around shared requirements, not ranks: send first the group
                # holding the best-ranked pair (ADR-38).
                position = {pair_id: i for i, pair_id in enumerate(pair_ids)}
                groups.sort(key=lambda group: min(position[p] for p in group.pairs))
            grouped_ids = {pair_id for group in groups for pair_id in group.pairs}
            for group in groups:
                args = [
                    str(current_run_id),
                    str(group.anchor),
                    *(str(pair_id) for pair_id in group.pairs),
                ]
                if dispatch(CLASSIFY_GROUP, args) is False:
                    _reset_work_leases(db, current_run_id, "pair", list(group.pairs), lease_until)
                else:
                    sent += len(group.pairs)
            for pair_id in pair_ids:
                if pair_id not in grouped_ids:
                    if dispatch(CLASSIFY_PAIR, [str(current_run_id), str(pair_id)]) is False:
                        _reset_work_leases(db, current_run_id, "pair", [pair_id], lease_until)
                    else:
                        sent += 1

    for item in check_items:
        if dispatch(CHECK_REQUIREMENT, [str(item.run_id), str(item.subject_id)]) is False:
            _reset_work_leases(db, item.run_id, "check", [item.subject_id], lease_until)
        else:
            sent += 1
    db.commit()
    return sent


def work_pending(db: Session, run_id: uuid.UUID, kind: WorkKind, subject_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(AnalysisWorkItem.subject_id)
            .join(AnalysisRun, AnalysisRun.id == AnalysisWorkItem.run_id)
            .where(
                AnalysisWorkItem.run_id == run_id,
                AnalysisWorkItem.kind == kind,
                AnalysisWorkItem.subject_id == subject_id,
                AnalysisWorkItem.outcome.is_(None),
                AnalysisRun.status == AnalysisRunStatus.RUNNING,
            )
        )
        is not None
    )


def pair_outcome(db: Session, pair_id: uuid.UUID) -> Outcome:
    pair = db.get(CandidatePair, pair_id)
    if (
        pair is None
        or not pair.is_active
        or pair.classification_status is ClassificationStatus.DONE
    ):
        return "done"  # a pair whose requirement disappeared has nothing left to do
    if pair.classification_status is ClassificationStatus.FAILED:
        return "failed"
    return "budget" if pair.last_error == "budget_exhausted" else "failed"


def check_outcome(db: Session, requirement_id: uuid.UUID) -> Outcome:
    requirement = db.get(Requirement, requirement_id)
    if (
        requirement is None
        or requirement.state in NOT_ANALYSED
        or requirement.single_checked_version == requirement.current_version
    ):
        return "done"
    return "failed"


def record_pairs(db: Session, run_id: uuid.UUID, outcomes: list[tuple[uuid.UUID, Outcome]]) -> None:
    """Count a group's pairs: done and failed ones first, then park the run if any is waiting
    for budget (its work item stays open and is grouped again when the run resumes)."""
    if not outcomes:
        return
    run = db.scalar(
        select(AnalysisRun)
        .where(
            AnalysisRun.id == run_id,
            AnalysisRun.status.in_((AnalysisRunStatus.RUNNING, AnalysisRunStatus.WAITING_BUDGET)),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        db.rollback()
        return
    by_subject = {
        item.subject_id: item
        for item in db.scalars(
            select(AnalysisWorkItem)
            .where(
                AnalysisWorkItem.run_id == run_id,
                AnalysisWorkItem.kind == "pair",
                AnalysisWorkItem.subject_id.in_([pair_id for pair_id, _ in outcomes]),
            )
            .execution_options(populate_existing=True)
        )
    }
    saw_budget = False
    for pair_id, outcome in outcomes:
        item = by_subject.get(pair_id)
        if item is None or item.outcome is not None:
            continue
        if outcome == "budget":
            saw_budget = True
            continue
        item.outcome = outcome
        if outcome == "done":
            run.pairs_done += 1
        else:
            run.pairs_failed += 1
    if (
        run.pairs_done + run.pairs_failed == run.pairs_total
        and run.checks_done + run.checks_failed == run.checks_total
    ):
        db.flush()
        _close(db, run)
        return
    if saw_budget:
        parked = db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.id == run_id, AnalysisRun.status == AnalysisRunStatus.RUNNING)
            .values(status=AnalysisRunStatus.WAITING_BUDGET)
            .returning(*_EVENT_COLUMNS)
        ).first()
        db.commit()
        if parked is not None:
            _publish(db, parked)
            send(AFTER_RUN, [str(run_id), PARKED])
        return
    db.commit()


def record(
    db: Session, run_id: uuid.UUID, kind: WorkKind, subject_id: uuid.UUID, outcome: Outcome
) -> None:
    """Record one terminal outcome per work item, even if Celery redelivers it."""
    run = db.scalar(
        select(AnalysisRun)
        .where(
            AnalysisRun.id == run_id,
            AnalysisRun.status.in_((AnalysisRunStatus.RUNNING, AnalysisRunStatus.WAITING_BUDGET)),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    item = db.get(AnalysisWorkItem, (run_id, kind, subject_id), populate_existing=True)
    if run is None or item is None or item.outcome is not None:
        db.rollback()
        return
    if outcome == "budget":
        parked = db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.id == run_id, AnalysisRun.status == AnalysisRunStatus.RUNNING)
            .values(status=AnalysisRunStatus.WAITING_BUDGET)
            .returning(*_EVENT_COLUMNS)
        ).first()
        db.commit()
        if parked is not None:
            _publish(db, parked)
            send(AFTER_RUN, [str(run_id), PARKED])
        return

    item.outcome = outcome
    column = {
        ("pair", "done"): "pairs_done",
        ("pair", "failed"): "pairs_failed",
        ("check", "done"): "checks_done",
        ("check", "failed"): "checks_failed",
    }[kind, outcome]
    setattr(run, column, getattr(run, column) + 1)
    if (
        run.pairs_done + run.pairs_failed == run.pairs_total
        and run.checks_done + run.checks_failed == run.checks_total
    ):
        db.flush()
        _close(db, run)
    else:
        db.commit()


def _close(db: Session, run: AnalysisRun, *, error: str | None = None) -> None:
    closed = db.execute(
        update(AnalysisRun)
        .where(AnalysisRun.id == run.id, AnalysisRun.finished_at.is_(None))
        .values(status=AnalysisRunStatus.DONE, finished_at=datetime.now(UTC), error_message=error)
        .returning(*_EVENT_COLUMNS)
    ).first()
    db.commit()
    db.expire(run)  # callers holding the run see it closed
    if closed is not None:  # only the task that closed it announces it
        _publish(db, closed)
        # Looked up at call time (not bound as a default) so tests can replace ``send``.
        send(AFTER_RUN, [str(run.id), CLOSED])


def after_run(db: Session, run_id: uuid.UUID, transition: str = CLOSED) -> None:
    """Follow-ups of a run that closed or parked for budget (``analysis.after_run``): the live-map
    delta once it is done, the result card in a posted requirement's thread (Keval, US-31) —
    "waiting for budget" first, rewritten with the results when the run finishes — and the
    clarification questions, queued as their own task because each is an LLM call (Madhav, US-09).
    Each step is best effort — a failed follow-up never reopens the run.

    ``transition`` is the change that queued the job. Only the closing job sends the map delta: a
    park job delivered after the resumed run finished also sees ``done`` and must not send a
    second delta for the same change (ADR-21). The card shows the run as it is now, so a late park
    job only rewrites it with the same results."""
    from app.classification.result_card import publish_card
    from app.graph import deltas
    from app.services import issues

    run = db.get(AnalysisRun, run_id)
    if run is None:
        return
    if transition == CLOSED and run.status is AnalysisRunStatus.DONE:
        try:  # Heet (US-58): rule checks need no model; before the issues, so they get one too
            from app.classification.llm_client import get_llm_client
            from app.search import rule_checker

            rule_checker.on_run(db, run, llm=get_llm_client())
        except Exception:
            db.rollback()
            logger.exception("Rule checks for run %s failed", run_id)
        try:
            issues.ConflictIssueOpener(db).on_run(run)
        except Exception:
            db.rollback()
            logger.exception("Auto conflict issues for run %s failed", run_id)
        try:
            deltas.run_finished(db, run)
        except Exception:
            db.rollback()
            logger.exception("Map delta for run %s failed", run_id)
        if run.error_message is None:  # Madhav (US-09): questions for its findings, queued
            send(CLARIFY_RUN, [str(run.id)])
        try:  # Madhav (US-45, US-38): suggestions queued; owners told what was found
            from app.notifications import hooks
            from app.suggestions import tasks as suggestion_tasks

            suggestion_tasks.for_run(db, run)
            hooks.results_for_run(db, run)
        except Exception:
            db.rollback()
            logger.exception("Suggestions or notifications for run %s failed", run_id)
    if run.status in (AnalysisRunStatus.DONE, AnalysisRunStatus.WAITING_BUDGET):
        try:
            publish_card(db, run)
        except Exception:
            db.rollback()
            logger.exception("Result card for run %s failed", run_id)


def resume_waiting(
    db: Session, *, budget: "BudgetGuard", llm_configured: bool, dispatch: Dispatch = send
) -> list[uuid.UUID]:
    """Resume every run parked for budget whose project has calls left again (Celery beat).
    Oldest first, so posts are answered in the order they were made. Returns the runs resumed."""
    resumed: list[uuid.UUID] = []
    runs = list(
        db.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.status == AnalysisRunStatus.WAITING_BUDGET)
            .order_by(AnalysisRun.created_at)
        )
    )
    for run in runs:
        left = budget.remaining(run.project_id)
        if left is not None and left <= 0:
            continue
        if resume_run(db, run.id, llm_configured=llm_configured, dispatch=dispatch):
            resumed.append(run.id)
    return resumed


def resume_run(
    db: Session, run_id: uuid.UUID, *, llm_configured: bool, dispatch: Dispatch = send
) -> bool:
    """Put a parked run back to work on what is still pending; done and failed items keep their
    counts. ``False`` when it was not waiting (someone else resumed it). Without an LLM the run
    closes and says so, as a fresh run would."""
    # Filtered on the status under the lock and re-read: a concurrent sweep may have loaded this
    # row as waiting and the session would otherwise keep that stale copy.
    run = db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.id == run_id, AnalysisRun.status == AnalysisRunStatus.WAITING_BUDGET)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        db.rollback()
        return False
    _resume_work(db, run, llm_configured=llm_configured, dispatch=dispatch)
    return True


def _resume_work(
    db: Session, run: AnalysisRun, *, llm_configured: bool, dispatch: Dispatch
) -> None:
    run.status = AnalysisRunStatus.RUNNING
    items = list(db.scalars(select(AnalysisWorkItem).where(AnalysisWorkItem.run_id == run.id)))
    if items:
        pending = [item for item in items if item.outcome is None]
        for item in pending:
            item.next_dispatch_at = None
        has_work = bool(pending)
        db.commit()
    else:
        # Pre-migration runs have counts but no work rows. Reconstruct only outstanding work.
        pair_ids, to_check = _pending_subject_work(db, run)
        run.pairs_total = run.pairs_done + run.pairs_failed + len(pair_ids)
        run.checks_total = run.checks_done + run.checks_failed + len(to_check)
        has_work = bool(pair_ids or to_check)
        _save_work(db, run, pair_ids, to_check, rank=llm_configured)
    _fan_out(db, run, has_work=has_work, llm_configured=llm_configured, dispatch=dispatch)


def recover_analysis(db: Session, *, llm_configured: bool, dispatch: Dispatch = send) -> None:
    """Recover unpublished work and interrupted claims after queue or worker outages."""
    dispatch_due_work(db, dispatch=dispatch)
    cutoff = datetime.now(UTC) - DELIVERY_LEASE
    unplanned = (
        ~select(AnalysisWorkItem.run_id).where(AnalysisWorkItem.run_id == AnalysisRun.id).exists()
    )
    stranded = list(
        db.scalars(
            select(AnalysisRun.id)
            .where(
                AnalysisRun.status == AnalysisRunStatus.RUNNING,
                AnalysisRun.started_at <= cutoff,
                unplanned,
            )
            .order_by(AnalysisRun.created_at)
            .limit(50)
        )
    )
    for run_id in stranded:
        run = db.scalar(
            select(AnalysisRun)
            .where(
                AnalysisRun.id == run_id,
                AnalysisRun.status == AnalysisRunStatus.RUNNING,
                unplanned,
            )
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if run is None:
            db.rollback()
            continue
        if run.scope is AnalysisScope.REQUIREMENT and not (run.pairs_total or run.checks_total):
            # This worker died before candidate generation finished.
            run.status = AnalysisRunStatus.QUEUED
            run.started_at = None
            db.commit()
        else:
            _resume_work(db, run, llm_configured=llm_configured, dispatch=dispatch)

    queued = list(
        db.scalars(
            select(AnalysisRun)
            .join(Project, Project.id == AnalysisRun.project_id)
            .join(Requirement, Requirement.id == AnalysisRun.subject_id, isouter=False)
            .where(
                AnalysisRun.scope == AnalysisScope.REQUIREMENT,
                AnalysisRun.status == AnalysisRunStatus.QUEUED,
                AnalysisRun.updated_at <= datetime.now(UTC) - timedelta(minutes=2),
                Project.status == ProjectStatus.ACTIVE,
            )
            .order_by(AnalysisRun.created_at)
            .limit(100)
            .with_for_update(of=AnalysisRun, skip_locked=True)
        )
    )
    for run in queued:
        run.updated_at = datetime.now(UTC)
    db.commit()
    for run in queued:
        dispatch_requirement_run(run.id, dispatch)


def _pending_subject_work(db: Session, run: AnalysisRun) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    requirement_ids = _subject_requirements(db, run)
    pair_ids = list(
        db.scalars(
            select(CandidatePair.id).where(
                CandidatePair.is_active,
                CandidatePair.classification_status == ClassificationStatus.PENDING,
                CandidatePair.requirement_a_id.in_(requirement_ids)
                | CandidatePair.requirement_b_id.in_(requirement_ids),
            )
        )
    )
    to_check = list(
        db.scalars(
            select(Requirement.id).where(
                Requirement.id.in_(requirement_ids),
                Requirement.state.not_in(NOT_ANALYSED),
                Requirement.single_checked_version.is_distinct_from(Requirement.current_version),
            )
        )
    )
    return pair_ids, to_check


def _subject_requirements(db: Session, run: AnalysisRun) -> list[uuid.UUID]:
    if run.scope is AnalysisScope.REQUIREMENT:
        return [run.subject_id]
    return list(db.scalars(select(Requirement.id).where(Requirement.document_id == run.subject_id)))


_EVENT_COLUMNS = (
    AnalysisRun.id,
    AnalysisRun.project_id,
    AnalysisRun.subject_id,
    AnalysisRun.status,
    AnalysisRun.scope,
    AnalysisRun.pairs_total,
    AnalysisRun.pairs_failed,
    AnalysisRun.checks_total,
    AnalysisRun.checks_failed,
)


def _publish(db: Session, row: Row[*tuple[Any, ...]]) -> None:
    """Announce ``analysis.completed`` from the row a transition returned (``_EVENT_COLUMNS``)."""
    project = db.get(Project, row.project_id)
    if project is None:
        return
    bus.publish(
        analysis_completed(
            workspace_id=project.workspace_id,
            project_id=project.id,
            run_id=row.id,
            subject_id=row.subject_id,
            status=row.status.value,
            scope=row.scope.value,
            pairs_total=row.pairs_total,
            pairs_failed=row.pairs_failed,
            checks_total=row.checks_total,
            checks_failed=row.checks_failed,
        )
    )
