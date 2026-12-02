"""Celery tasks owned by Role 5 (orchestration)."""

import logging
import uuid

from celery import Task

from app.core.celery_app import celery_app
from app.core.database import session_scope
from app.core.errors import AppError

logger = logging.getLogger(__name__)


@celery_app.task(name="system.ping")
def ping() -> str:
    """Round-trips API -> Redis -> worker; used by the smoke test to prove the queue works."""
    return "pong"


@celery_app.task(name="documents.process")
def process_document_task(document_id: str) -> str:
    """Extract and persist the requirements of an uploaded document (US-01 -> US-02 -> US-04).

    Takes the id as a string because task arguments travel as JSON. Returns the outcome
    (``done`` / ``failed`` / ``skipped``). See ``app.services.processing`` for semantics.
    """
    # Imported here so the API process, which only *sends* this task, never loads the PDF/DOCX
    # parsing stack.
    from app.services.processing import ProcessingOutcome, process_document

    with session_scope() as db:
        outcome = process_document(db, uuid.UUID(document_id))
    if outcome is ProcessingOutcome.DONE:
        dispatch_analysis(document_id)
    return outcome.value


def dispatch_analysis(document_id: str) -> None:
    """Queue the analysis of a processed document: embedding, candidates, classification
    (``app.services.analysis_orchestrator``). By task name, so this module never imports the model
    stack. Best effort: the document is already ``done``, and the analysis can be re-run."""
    try:
        celery_app.send_task("analysis.run_document", args=[document_id], retry=False)
    except Exception:
        logger.warning("Could not queue analysis of document %s", document_id, exc_info=True)


@celery_app.task(name="join_codes.expire")
def expire_join_codes_task() -> list[int]:
    """Mark expired join codes and 14-day-old join requests (US-25; scheduled by Celery beat)."""
    from app.services.join_codes import expire_stale

    with session_scope() as db:
        return list(expire_stale(db))


# ── Analysis (Parth — orchestration of Heet's and Keval's stages, US-05) ───────────────────
@celery_app.task(name="analysis.run_document")
def run_document_task(document_id: str) -> str | None:
    """Embed a processed document, then (once the project is active) find candidate pairs and fan
    out their classification. Returns the analysis run id, or ``None`` while in Setup."""
    from app.classification.llm_client import get_llm_client
    from app.embeddings.model import get_embedder
    from app.embeddings.store import embed_document
    from app.services.analysis_orchestrator import start_document_run

    with session_scope() as db:
        embed_document(db, uuid.UUID(document_id), get_embedder())
        run = start_document_run(
            db, uuid.UUID(document_id), llm_configured=get_llm_client() is not None
        )
        return str(run.id) if run else None


@celery_app.task(
    name="analysis.run_requirement",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=300,
    max_retries=3,
)
def run_requirement_task(run_id: str) -> str | None:
    """Live analysis of a posted requirement (US-31): embed it, pair it with its neighbours and
    fan out. Returns the run id, or ``None`` if the run was not waiting to start. A failed start
    hands the run back as queued, so the retry (or the project's next activation) starts it."""
    from app.classification.llm_client import get_llm_client
    from app.embeddings.model import get_embedder
    from app.services.analysis_orchestrator import start_requirement_run

    with session_scope() as db:
        run = start_requirement_run(
            db,
            uuid.UUID(run_id),
            llm_configured=get_llm_client() is not None,
            embedder=get_embedder(),
        )
        return str(run.id) if run else None


@celery_app.task(name="analysis.after_run")
def after_run_task(run_id: str, transition: str = "closed") -> None:
    """Follow-ups of a closed or parked run: map delta, result card, clarification questions."""
    from app.services.analysis_orchestrator import after_run

    with session_scope() as db:
        after_run(db, uuid.UUID(run_id), transition)


@celery_app.task(name="analysis.resume_waiting")
def resume_waiting_task() -> list[str]:
    """Resume runs parked for budget once their project has calls left (NFR-28, Celery beat)."""
    from app.classification.budget import get_budget_guard
    from app.classification.llm_client import get_llm_client
    from app.services.analysis_orchestrator import resume_waiting

    with session_scope() as db:
        resumed = resume_waiting(
            db, budget=get_budget_guard(), llm_configured=get_llm_client() is not None
        )
        return [str(run_id) for run_id in resumed]


@celery_app.task(name="analysis.recover")
def recover_analysis_task() -> None:
    """Retry analysis deliveries and reclaim expired extraction attempts (US-03)."""
    from app.classification.llm_client import get_llm_client
    from app.services.analysis_orchestrator import recover_analysis, send
    from app.services.processing import expired_documents

    with session_scope() as db:
        recover_analysis(db, llm_configured=get_llm_client() is not None)
        document_ids = expired_documents(db)
    for document_id in document_ids:
        send("documents.process", [str(document_id)])


def _backoff(retries: int) -> int:
    return int(min(300, 10 * 2**retries))


@celery_app.task(name="analysis.classify_pair", bind=True, max_retries=5)
def classify_pair_in_run_task(self: Task, run_id: str, pair_id: str) -> str:
    """Classify one pair of a run and count it (done, failed or waiting for budget)."""
    from app.classification.budget import BudgetExceededError
    from app.classification.llm_client import LLMUnavailableError, get_llm_client
    from app.classification.tasks import classify_candidate_pair
    from app.models import CandidatePair, ClassificationStatus
    from app.services import analysis_orchestrator as orchestrator

    run_uuid, pair_uuid = uuid.UUID(run_id), uuid.UUID(pair_id)
    llm = get_llm_client()
    with session_scope() as db:
        if not orchestrator.work_pending(db, run_uuid, "pair", pair_uuid):
            return "skipped"
        try:
            if llm is not None:
                classify_candidate_pair(db, pair_uuid, llm, run_id=run_uuid)
        except LLMUnavailableError as exc:
            if self.request.retries < (self.max_retries or 0):
                raise self.retry(exc=exc, countdown=_backoff(self.request.retries)) from exc
            db.rollback()
            pair = db.get(CandidatePair, pair_uuid, with_for_update=True)
            if (
                pair is not None and pair.classification_status is ClassificationStatus.PENDING
            ):  # gave up: recorded, never dropped (G1)
                pair.classification_status = ClassificationStatus.FAILED
                pair.last_error = "provider_unavailable"
                db.commit()
        except BudgetExceededError:
            db.rollback()
        except AppError:  # e.g. the project went back to Setup
            db.rollback()
        outcome = orchestrator.pair_outcome(db, pair_uuid)
        orchestrator.record(db, run_uuid, "pair", pair_uuid, outcome)
        return outcome


@celery_app.task(name="analysis.classify_group", bind=True, max_retries=5)
def classify_group_in_run_task(self: Task, run_id: str, anchor_id: str, *pair_ids: str) -> str:
    """Classify the pairs of one group (all share ``anchor_id``) in one LLM call and count each
    (done, failed or waiting for budget). A retry pays only for the pairs still pending."""
    from sqlalchemy import select

    from app.classification.budget import BudgetExceededError
    from app.classification.llm_client import LLMUnavailableError, get_llm_client
    from app.classification.tasks import classify_pair_group
    from app.models import CandidatePair, ClassificationStatus
    from app.services import analysis_orchestrator as orchestrator

    run_uuid, anchor_uuid = uuid.UUID(run_id), uuid.UUID(anchor_id)
    ids = [uuid.UUID(pair_id) for pair_id in pair_ids]
    llm = get_llm_client()
    with session_scope() as db:
        ids = [
            pair_id for pair_id in ids if orchestrator.work_pending(db, run_uuid, "pair", pair_id)
        ]
        if not ids:
            return "skipped"
        try:
            if llm is not None:
                classify_pair_group(db, anchor_uuid, ids, llm, run_id=run_uuid)
        except LLMUnavailableError as exc:
            if self.request.retries < (self.max_retries or 0):
                raise self.retry(exc=exc, countdown=_backoff(self.request.retries)) from exc
            db.rollback()
            for pair in db.scalars(
                select(CandidatePair).where(CandidatePair.id.in_(ids)).with_for_update()
            ):
                if pair.classification_status is ClassificationStatus.PENDING:
                    pair.classification_status = ClassificationStatus.FAILED  # gave up (G1)
                    pair.last_error = "provider_unavailable"
            db.commit()
        except BudgetExceededError:
            db.rollback()
        except AppError:  # e.g. the project went back to Setup
            db.rollback()
        outcomes = [(pair_id, orchestrator.pair_outcome(db, pair_id)) for pair_id in ids]
        orchestrator.record_pairs(db, run_uuid, outcomes)
        return ",".join(outcome for _, outcome in outcomes)


@celery_app.task(name="analysis.check_requirement", bind=True, max_retries=5)
def check_requirement_in_run_task(self: Task, run_id: str, requirement_id: str) -> str:
    """Check one requirement of a run for Ambiguous / Incomplete and count it."""
    from app.classification.budget import BudgetExceededError
    from app.classification.llm_client import LLMUnavailableError, get_llm_client
    from app.classification.tasks import classify_requirement
    from app.services import analysis_orchestrator as orchestrator

    run_uuid, requirement_uuid = uuid.UUID(run_id), uuid.UUID(requirement_id)
    llm = get_llm_client()
    budget = False
    with session_scope() as db:
        if not orchestrator.work_pending(db, run_uuid, "check", requirement_uuid):
            return "skipped"
        try:
            if llm is not None:
                classify_requirement(db, requirement_uuid, llm, run_id=run_uuid)
        except LLMUnavailableError as exc:
            if self.request.retries < (self.max_retries or 0):
                raise self.retry(exc=exc, countdown=_backoff(self.request.retries)) from exc
            db.rollback()
        except BudgetExceededError:
            db.rollback()
            budget = True
        except AppError:
            db.rollback()
        outcome = "budget" if budget else orchestrator.check_outcome(db, requirement_uuid)
        orchestrator.record(db, run_uuid, "check", requirement_uuid, outcome)
        return outcome
