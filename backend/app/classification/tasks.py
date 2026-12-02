"""Classification of candidate pairs and single requirements (Keval — US-05, US-07; G1).

``classify_candidate_pair`` (Conflicting / Duplicate / Dependent) and ``classify_requirement``
(Ambiguous / Incomplete) each — and ``classify_pair_group``, which asks every pair sharing one
requirement in a single call (one vs many, NFR-28), per pair:

1. lock their subject row, and skip it if it was already classified for the current requirement
   versions (no second LLM call for an unchanged pair or requirement);
2. refuse while the project is in Setup (ContextGate, FR-103);
3. build the context pack and call the classifier — re-asking up to 3 times on invalid output;
4. store a ``Finding`` when there is an issue, with its explanation and located evidence
   (US-07), the context version (FR-105), the prompt version and the verbatim model output (FR-20).

Per-pair status (gap G1): a pair ends ``done`` (with or without a finding) or ``failed`` with a
machine-readable ``last_error`` — invalid output after the retries, or a refusal — and is never
silently dropped. An unavailable provider leaves it ``pending`` and the Celery task retries with
backoff; an exhausted budget leaves it ``pending`` with ``last_error = "budget_exhausted"`` for the
orchestrator to park the run (``waiting_budget``).

A single requirement has no status row: ``requirements.single_checked_version`` records the version
checked, and stays behind on failure so the next run tries again.
"""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.classification import severity
from app.classification.budget import BudgetExceededError
from app.classification.classifier import Classifier, as_input, gate_dependent, handoff_dependency
from app.classification.context_pack import ContextPack, ContextPackBuilder
from app.classification.explain import Subject, explain_pair, explain_single
from app.classification.llm_client import (
    LLMClient,
    LLMError,
    LLMOutputError,
    LLMRefusedError,
    LLMUnavailableError,
    get_llm_client,
)
from app.classification.prompting import (
    GROUP_PROMPT_LABEL,
    HANDOFF_PROMPT_LABEL,
    PROMPT_VERSION,
    SINGLE_PROMPT_VERSION,
)
from app.classification.schemas import PairClassificationOutput
from app.context import service as context_service
from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import session_scope
from app.core.errors import AppError
from app.embeddings.handoff import handoffs
from app.models import (
    CandidatePair,
    ClassificationStatus,
    Finding,
    FindingCategory,
    Project,
    Requirement,
    RequirementState,
)

logger = logging.getLogger(__name__)

NOT_ANALYSED = (RequirementState.REJECTED, RequirementState.DEPRECATED)
LLM_ERROR = "llm_error"  # the provider rejected the request (bad request, credentials, model)


def _subject(requirement: Requirement) -> Subject:
    return Subject(id=requirement.id, label=as_input(requirement).id, text=requirement.body)


def _live_pair_finding(db: Session, pair_id: uuid.UUID) -> Finding | None:
    return db.scalar(
        select(Finding).where(
            Finding.candidate_pair_id == pair_id,
            ~Finding.is_stale,
            # Only the AI's own finding: a raised concern or a rule finding never stands in for
            # the analysis, which may still be asked to confirm a rule (US-58).
            Finding.source == "ai",
        )
    )


def _finish(pair: CandidatePair, a: Requirement, b: Requirement) -> None:
    pair.classification_status = ClassificationStatus.DONE
    pair.attempts += 1
    pair.last_error = None
    pair.classified_at = datetime.now(UTC)
    pair.a_version, pair.b_version = a.current_version, b.current_version


def _fail(pair: CandidatePair, code: str) -> None:
    pair.classification_status = ClassificationStatus.FAILED
    pair.attempts += 1
    pair.last_error = code


def _requirements_current(
    db: Session, a: Requirement, b: Requirement, versions: tuple[int, int]
) -> bool:
    # Lock in canonical order after the model call. A merge either precedes this write
    # (we discard the old result), or follows it and can mark the new finding stale.
    for requirement in (a, b):
        db.refresh(
            requirement,
            attribute_names=["current_version", "state"],
            with_for_update={"key_share": True},
        )
    return (a.current_version, b.current_version) == versions and not (
        a.state in NOT_ANALYSED or b.state in NOT_ANALYSED
    )


def _pair_still_current(
    db: Session, a: Requirement, b: Requirement, versions: tuple[int, int]
) -> bool:
    if _requirements_current(db, a, b, versions):
        return True
    db.rollback()
    return False


def _already_classified(
    db: Session, pair: CandidatePair, a: Requirement, b: Requirement
) -> tuple[bool, Finding | None]:
    """True when the pair needs no LLM call: classified for these versions, or a live AI finding
    stands for it."""
    versions = (a.current_version, b.current_version)
    classified_versions = (pair.a_version, pair.b_version)
    live = _live_pair_finding(db, pair.id)
    legacy_match = live is not None and classified_versions == (None, None) and versions == (1, 1)
    if (
        classified_versions == versions
        and (live is not None or pair.classification_status is ClassificationStatus.DONE)
        or legacy_match
    ):
        if pair.classification_status is not ClassificationStatus.DONE or legacy_match:
            _finish(pair, a, b)  # classified before G1 existed (Sprint 1 findings)
        return True, live
    return False, live


def _verified_handoff(
    a: Requirement, b: Requirement, *, project: Project, pack: ContextPack, llm: LLMClient
) -> tuple[PairClassificationOutput, str] | None:
    """For a pair the classifier called None: when one requirement uses what the other
    establishes (``app.embeddings.handoff``), ask the directed hand-off check. On benchmark v2
    every labelled dependency the classifier missed was such a pair (eval/reports/handoff.md).

    Returns the Dependent verdict and the hint it confirmed, or ``None``. The check is an extra:
    a refusal, invalid output, an outage or an exhausted budget leaves the pair's None verdict
    as it was rather than failing a pair that was classified."""
    if not get_settings().llm_handoff_verifier:
        return None
    for found in handoffs({a.id: a.body, b.id: b.body}):
        consumer, producer = (a, b) if found.consumer == a.id else (b, a)
        try:
            verdict = Classifier(llm).verify_handoff(
                as_input(consumer),
                as_input(producer),
                found.what,
                pack=pack,
                project_id=project.id,
            )
        except (LLMError, BudgetExceededError) as error:
            logger.warning("Hand-off check skipped: %s", type(error).__name__)
            return None
        output = handoff_dependency(verdict, consumer_is_a=consumer.id == a.id)
        if output is not None:
            return output, found.what
    return None


def _store_pair_result(
    db: Session,
    pair: CandidatePair,
    a: Requirement,
    b: Requirement,
    output: PairClassificationOutput,
    *,
    project: Project,
    pack: ContextPack,
    run_id: uuid.UUID | None,
    llm: LLMClient,
    prompt_version: str,
    live: Finding | None = None,
    extra: dict[str, str] | None = None,
) -> Finding | None:
    """Mark the pair done and store its finding when there is an issue. ``output`` is oriented
    A = ``pair.requirement_a``, as everything that reads a stored direction expects."""
    if live is not None:
        live.is_stale = True  # repair old findings written after their requirement was edited
    _finish(pair, a, b)
    output = gate_dependent(output, pair.similarity_score, project.similarity_threshold)
    if not output.is_issue:
        verified = _verified_handoff(a, b, project=project, pack=pack, llm=llm)
        if verified is None:
            return None
        output, hint = verified
        prompt_version = HANDOFF_PROMPT_LABEL
        # FR-20: the first verdict was None; the finding comes from the directed check
        extra = {**(extra or {}), "first_verdict": "None", "handoff_hint": hint}
    explanation = explain_pair(output, _subject(a), _subject(b))
    finding = Finding(
        project_id=project.id,
        document_id=a.document_id or b.document_id,
        candidate_pair_id=pair.id,
        analysis_run_id=run_id,
        category=FindingCategory(output.category),
        confidence=output.confidence,
        rationale=output.rationale,
        explanation=explanation.text,
        evidence_spans=explanation.evidence_spans,
        original_ai_output={**output.model_dump(mode="json"), **(extra or {})},
        context_version=pack.context_version,
        prompt_version=prompt_version,
        llm_model=llm.model,
    )
    severity.apply_proposal(finding, [a, b])  # US-08: how bad, beside how sure
    try:
        with db.begin_nested():
            db.add(finding)
            db.flush()
    except IntegrityError:  # another delivery of this task stored it first
        return None
    return finding


def _flipped(output: PairClassificationOutput) -> PairClassificationOutput:
    """The same verdict with A and B swapped (only a Dependent direction changes)."""
    if output.dependency_direction is None:
        return output
    swapped = (
        "B_depends_on_A" if output.dependency_direction == "A_depends_on_B" else "A_depends_on_B"
    )
    return output.model_copy(update={"dependency_direction": swapped})


def classify_pair_group(
    db: Session,
    anchor_id: uuid.UUID,
    pair_ids: list[uuid.UUID],
    llm: LLMClient,
    *,
    run_id: uuid.UUID | None = None,
) -> list[Finding]:
    """Classify every pair of ``pair_ids`` — each contains ``anchor_id`` — in one LLM call: the
    anchor against the other requirement of each pair (``Classifier.classify_against``).

    Per pair the result is what :func:`classify_candidate_pair` would record: ``done`` (with or
    without a finding), ``failed`` (invalid output after the re-asks, or refused), or left
    ``pending`` (budget exhausted, or the provider unavailable — then this raises after the
    verdicts already received are stored, so a retry only pays for the rest)."""
    pairs = list(
        db.scalars(
            select(CandidatePair)
            .where(CandidatePair.id.in_(pair_ids), CandidatePair.is_active)
            .order_by(CandidatePair.id)  # one lock order, so two groups never deadlock
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    anchor = db.get(Requirement, anchor_id, populate_existing=True)
    if anchor is None or anchor.state in NOT_ANALYSED:
        db.commit()
        return []
    todo: list[
        tuple[CandidatePair, Requirement, Requirement, Requirement, tuple[int, int], Finding | None]
    ] = []
    for pair in sorted(pairs, key=lambda p: pair_ids.index(p.id)):
        a = db.get(Requirement, pair.requirement_a_id, populate_existing=True)
        b = db.get(Requirement, pair.requirement_b_id, populate_existing=True)
        if (
            a is None
            or b is None
            or anchor.id not in (a.id, b.id)
            or a.state in NOT_ANALYSED
            or b.state in NOT_ANALYSED
        ):
            continue
        done, live = _already_classified(db, pair, a, b)
        if not done:
            other = b if a.id == anchor.id else a
            todo.append((pair, a, b, other, (a.current_version, b.current_version), live))
    project = db.get(Project, anchor.project_id)
    if not todo or project is None:
        db.commit()
        return []
    context_service.ensure_analysis_allowed(db, project)  # 409 project_in_setup in Setup

    others = [other for _, _, _, other, _, _ in todo]
    vector = (
        anchor.embedding.vector
        if anchor.embedding
        else next((other.embedding.vector for other in others if other.embedding), None)
    )
    pack = ContextPackBuilder(db).build(
        project,
        query_text="\n".join([anchor.body, *(other.body for other in others)]),
        query_vector=vector,
    )
    try:
        outcome = Classifier(llm).classify_against(
            as_input(anchor),
            [as_input(other) for other in others],
            pack=pack,
            project_id=project.id,
        )
    except LLMRefusedError:
        for pair, a, b, _, versions, _ in todo:
            if _requirements_current(db, a, b, versions):
                _fail(pair, "refused")
        db.commit()
        return []
    except BudgetExceededError:
        for pair, a, b, _, versions, _ in todo:
            if _requirements_current(db, a, b, versions):
                pair.last_error = "budget_exhausted"  # stays pending
        db.commit()
        raise
    except LLMUnavailableError:
        raise
    except LLMError:  # e.g. the provider rejected the request (Groq: JSON mode failed)
        for pair, a, b, _, versions, _ in todo:
            if _requirements_current(db, a, b, versions):
                _fail(pair, LLM_ERROR)
        db.commit()
        logger.warning("Group of %s failed: the provider rejected the request", anchor.id)
        return []

    grouped = len(todo) > 1  # a group of one was asked with the pair prompt
    findings: list[Finding] = []
    for index, output in outcome.results.items():
        pair, a, b, _, versions, live = todo[index]
        if not _requirements_current(db, a, b, versions):
            continue
        finding = _store_pair_result(
            db,
            pair,
            a,
            b,
            output if a.id == anchor.id else _flipped(output),
            project=project,
            pack=pack,
            run_id=run_id,
            llm=llm,
            prompt_version=GROUP_PROMPT_LABEL if grouped else PROMPT_VERSION,
            live=live,
            # FR-20: how it was asked — the focus requirement was A in the model's verdict
            extra={"focus_requirement": as_input(anchor).id} if grouped else None,
        )
        if finding is not None:
            findings.append(finding)
    for index in outcome.unanswered:
        pair, a, b, _, versions, _ = todo[index]
        if not _requirements_current(db, a, b, versions):
            continue
        if outcome.stopped is None:
            _fail(pair, "invalid_output")
        elif isinstance(outcome.stopped, LLMRefusedError):
            _fail(pair, "refused")
        elif isinstance(outcome.stopped, BudgetExceededError):
            pair.last_error = "budget_exhausted"
        elif not isinstance(outcome.stopped, LLMUnavailableError):
            _fail(pair, LLM_ERROR)
        # LLMUnavailableError: stays pending for the task's retry
    db.commit()
    if isinstance(outcome.stopped, (BudgetExceededError, LLMUnavailableError)):
        raise outcome.stopped
    if outcome.unanswered and outcome.stopped is None:
        logger.warning(
            "Group of %s: %d of %d pairs failed (invalid output after retries)",
            anchor.id,
            len(outcome.unanswered),
            len(todo),
        )
    return findings


def classify_candidate_pair(
    db: Session, pair_id: uuid.UUID, llm: LLMClient, *, run_id: uuid.UUID | None = None
) -> Finding | None:
    """Classify one pair; returns the new finding, or ``None`` (no issue, already classified,
    or failed — see ``pair.classification_status``)."""
    pair = db.scalar(
        select(CandidatePair)
        .where(CandidatePair.id == pair_id, CandidatePair.is_active)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if pair is None:
        return None
    a = db.get(Requirement, pair.requirement_a_id, populate_existing=True)
    b = db.get(Requirement, pair.requirement_b_id, populate_existing=True)
    if a is None or b is None or a.state in NOT_ANALYSED or b.state in NOT_ANALYSED:
        return None
    versions = (a.current_version, b.current_version)
    done, live = _already_classified(db, pair, a, b)
    if done:
        db.commit()
        return None
    project = db.get(Project, a.project_id)
    if project is None:
        return None
    context_service.ensure_analysis_allowed(db, project)  # 409 project_in_setup in Setup

    vector = a.embedding.vector if a.embedding else (b.embedding.vector if b.embedding else None)
    pack = ContextPackBuilder(db).build(
        project, query_text=f"{a.body}\n{b.body}", query_vector=vector
    )
    try:
        output = Classifier(llm).classify_pair(
            as_input(a), as_input(b), pack=pack, project_id=project.id
        )
    except LLMOutputError:
        if not _pair_still_current(db, a, b, versions):
            return None
        _fail(pair, "invalid_output")
        db.commit()
        logger.warning("Pair %s failed: invalid output after retries", pair.id)
        return None
    except LLMRefusedError:
        if not _pair_still_current(db, a, b, versions):
            return None
        _fail(pair, "refused")
        db.commit()
        return None
    except BudgetExceededError:
        if not _pair_still_current(db, a, b, versions):
            return None
        pair.last_error = "budget_exhausted"  # stays pending
        db.commit()
        raise
    except LLMUnavailableError:
        raise
    except LLMError:
        # Not an outage, so no retry — but counted and visible (G1): uncaught, it ended the
        # Celery task before the pair was counted and the run never closed.
        if not _pair_still_current(db, a, b, versions):
            return None
        _fail(pair, LLM_ERROR)
        db.commit()
        logger.warning("Pair %s failed: the provider rejected the request", pair.id)
        return None

    if not _pair_still_current(db, a, b, versions):
        return None
    finding = _store_pair_result(
        db,
        pair,
        a,
        b,
        output,
        project=project,
        pack=pack,
        run_id=run_id,
        llm=llm,
        prompt_version=PROMPT_VERSION,
        live=live,
    )
    db.commit()
    return finding


def classify_requirement(
    db: Session, requirement_id: uuid.UUID, llm: LLMClient, *, run_id: uuid.UUID | None = None
) -> Finding | None:
    """Check one requirement for Ambiguous / Incomplete; returns the new finding or ``None``."""
    requirement = db.scalar(
        select(Requirement).where(Requirement.id == requirement_id).with_for_update()
    )
    if requirement is None or requirement.state in NOT_ANALYSED:
        return None
    if requirement.single_checked_version == requirement.current_version:
        return None
    project = db.get(Project, requirement.project_id)
    if project is None:
        return None
    context_service.ensure_analysis_allowed(db, project)

    vector = requirement.embedding.vector if requirement.embedding else None
    pack = ContextPackBuilder(db).build(project, query_text=requirement.body, query_vector=vector)
    try:
        output = Classifier(llm).classify_single(
            as_input(requirement), pack=pack, project_id=project.id
        )
    except (LLMOutputError, LLMRefusedError) as exc:
        db.rollback()
        logger.warning("Requirement %s not checked: %s", requirement_id, type(exc).__name__)
        return None

    requirement.single_checked_version = requirement.current_version
    finding: Finding | None = None
    if output.is_issue:
        explanation = explain_single(output, _subject(requirement))
        finding = Finding(
            project_id=project.id,
            document_id=requirement.document_id,
            requirement_id=requirement.id,
            analysis_run_id=run_id,
            category=FindingCategory(output.category),
            confidence=output.confidence,
            rationale=output.rationale,
            explanation=explanation.text,
            evidence_spans=explanation.evidence_spans,
            original_ai_output=output.model_dump(mode="json"),
            context_version=pack.context_version,
            prompt_version=SINGLE_PROMPT_VERSION,
            llm_model=llm.model,
        )
        severity.apply_proposal(finding, [requirement])
        db.add(finding)
    db.commit()
    return finding


@celery_app.task(
    name="classification.classify_pair",
    bind=True,
    autoretry_for=(LLMUnavailableError,),
    retry_backoff=True,
    retry_backoff_max=300,
    max_retries=5,
)
def classify_pair_task(self: object, pair_id: str, run_id: str | None = None) -> str | None:
    """Returns the finding id, or ``None``."""
    llm = get_llm_client()
    if llm is None:
        logger.warning("Pair %s not classified: no LLM is configured", pair_id)
        return None
    with session_scope() as db:
        try:
            finding = classify_candidate_pair(
                db, uuid.UUID(pair_id), llm, run_id=uuid.UUID(run_id) if run_id else None
            )
        except LLMUnavailableError:
            raise
        except (LLMError, BudgetExceededError, AppError) as exc:
            logger.warning("Pair %s not classified: %s", pair_id, exc)
            return None
        return str(finding.id) if finding else None


@celery_app.task(
    name="classification.classify_requirement",
    autoretry_for=(LLMUnavailableError,),
    retry_backoff=True,
    retry_backoff_max=300,
    max_retries=5,
)
def classify_requirement_task(requirement_id: str, run_id: str | None = None) -> str | None:
    llm = get_llm_client()
    if llm is None:
        return None
    with session_scope() as db:
        try:
            finding = classify_requirement(
                db, uuid.UUID(requirement_id), llm, run_id=uuid.UUID(run_id) if run_id else None
            )
        except LLMUnavailableError:
            raise
        except (LLMError, BudgetExceededError, AppError) as exc:
            logger.warning("Requirement %s not checked: %s", requirement_id, exc)
            return None
        return str(finding.id) if finding else None
