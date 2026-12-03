"""CandidatePair, Finding and Clarification models (Role 5 schema; written by Roles 2/3/4)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, enum_column
from app.models.enums import (
    AnalysisRunStatus,
    AnalysisScope,
    ClassificationStatus,
    FindingCategory,
    FindingStatus,
    Severity,
)
from app.models.requirement import Requirement


class CandidatePair(UUIDPrimaryKeyMixin, Base):
    """Two requirements the embedding pre-filter judged similar enough to send to the LLM.

    Pairs are stored **once**, in canonical order (``requirement_a_id < requirement_b_id``).
    Use :meth:`ordered` so (A, B) and (B, A) can't both exist.
    """

    __tablename__ = "candidate_pairs"
    __table_args__ = (
        UniqueConstraint("requirement_a_id", "requirement_b_id"),
        CheckConstraint("requirement_a_id < requirement_b_id", name="canonical_order"),
        CheckConstraint("similarity_score BETWEEN -1 AND 1", name="similarity_range"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        Index("ix_candidate_pairs_requirement_b_id", "requirement_b_id"),
        Index("ix_candidate_pairs_classification_status", "classification_status"),
    )

    requirement_a_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE")
    )
    requirement_b_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE")
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    similarity_score: Mapped[float] = mapped_column(Float)  # cosine similarity (FR-09, FR-10)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Per-pair classification status (gap G1, migration 0006). ``a_version``/``b_version`` are
    # the requirement versions last classified, so an unchanged pair is never paid for twice.
    classification_status: Mapped[ClassificationStatus] = mapped_column(
        enum_column(ClassificationStatus, "classification_status"),
        default=ClassificationStatus.PENDING,
        server_default=ClassificationStatus.PENDING.value,
    )
    attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # Machine-readable reason of the last failure (e.g. "invalid_output"); never model text.
    last_error: Mapped[str | None] = mapped_column(String(64))
    classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    a_version: Mapped[int | None]
    b_version: Mapped[int | None]
    # ADR-38 ranking signal, kept so an order can be explained; never a verdict (DR-10).
    # ``nli_entailment`` is the mutual one: min(P(entail | A→B), P(entail | B→A)).
    nli_contradiction: Mapped[float | None] = mapped_column(Float)
    nli_entailment: Mapped[float | None] = mapped_column(Float)
    nli_model: Mapped[str | None] = mapped_column(String(128))

    requirement_a: Mapped[Requirement] = relationship(foreign_keys=[requirement_a_id])
    requirement_b: Mapped[Requirement] = relationship(foreign_keys=[requirement_b_id])

    @staticmethod
    def ordered(first: uuid.UUID, second: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
        """Return the two ids in the canonical order required by the CHECK constraint."""
        if first == second:
            raise ValueError("A requirement cannot be paired with itself")
        return (first, second) if first < second else (second, first)


class Finding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An issue found by the LLM classifier, a rule check or a person, reviewed by a human
    (FR-13, FR-14, FR-18, FR-97, FR-101)."""

    __tablename__ = "findings"
    __table_args__ = (
        # A finding is about a pair (Conflicting/Duplicate/Dependent) or about a single
        # requirement (Incomplete/Ambiguous) — exactly one of the two references is set.
        CheckConstraint("num_nonnulls(candidate_pair_id, requirement_id) = 1", name="subject"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint(
            "merged_into_id IS NULL OR merged_into_id <> id", name="not_merged_into_itself"
        ),
        CheckConstraint("source IN ('ai', 'rule', 'person')", name="source_values"),
        CheckConstraint("(source = 'rule') = (rule_id IS NOT NULL)", name="rule_has_rule_id"),
        CheckConstraint(
            "severity_source IS NULL OR severity_source IN ('system', 'person', 'reviewer')",
            name="severity_source_values",
        ),
        CheckConstraint(
            "severity_proposed IS NULL OR severity_proposed IN ('low', 'medium', 'high')",
            name="severity_proposed_values",
        ),
        Index("ix_findings_document_id_status", "document_id", "status"),
        Index("ix_findings_document_id_category", "document_id", "category"),
        Index("ix_findings_project_id_status", "project_id", "status"),
        # Idempotent classification (migration 0006c): one live AI finding per pair. A finding
        # made stale by an edit (S4) no longer counts; a person's concern (0010a) and rule
        # findings (0010b, one per pair and rule) live beside it.
        # Single-requirement checks are kept idempotent by ``requirements.single_checked_version``.
        Index(
            "uq_findings_live_pair",
            "candidate_pair_id",
            unique=True,
            postgresql_where=text(
                "candidate_pair_id IS NOT NULL AND NOT is_stale AND source = 'ai'"
            ),
        ),
        Index(
            "uq_findings_live_rule",
            "candidate_pair_id",
            "rule_id",
            unique=True,
            postgresql_where=text(
                "candidate_pair_id IS NOT NULL AND NOT is_stale AND source = 'rule'"
            ),
        ),
    )

    # Every finding belongs to the project of its requirements (migration 0006c).
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    # Denormalised from the pair/requirement so "findings for a document" (FR-27) needs no join.
    # NULL when the requirements were posted rather than extracted (US-30).
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    analysis_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    candidate_pair_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("candidate_pairs.id", ondelete="CASCADE")
    )
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[FindingCategory] = mapped_column(
        enum_column(FindingCategory, "finding_category")
    )
    confidence: Mapped[float] = mapped_column(Float)
    rationale: Mapped[str] = mapped_column(Text)
    # US-07: the plain-language explanation shown on the finding card (built by
    # ``app.classification.explain`` from the model output), and the quoted clauses located in
    # the requirement text: [{"requirement_id", "label", "quote", "start", "end"}].
    explanation: Mapped[str | None] = mapped_column(Text)
    evidence_spans: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    prompt_version: Mapped[str | None] = mapped_column(String(16))
    # "<provider>/<model>" that produced it (ADR-31, migration 0006g); NULL before Sprint 3.
    llm_model: Mapped[str | None] = mapped_column(String(80))
    # Set when a requirement it is about changes (US-34, Sprint 4); stale findings are history.
    is_stale: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    status: Mapped[FindingStatus] = mapped_column(
        enum_column(FindingStatus, "finding_status"),
        default=FindingStatus.FLAGGED,
        server_default=FindingStatus.FLAGGED.value,
    )
    severity: Mapped[Severity | None] = mapped_column(enum_column(Severity, "finding_severity"))
    # Who set the severity now in force (US-08, migration 0009a): ``system``, ``person`` (whoever
    # raised a concern) or ``reviewer`` (an override). ``severity_proposed`` keeps what the system
    # proposed so an override never hides it; the other columns record the override.
    severity_source: Mapped[str | None] = mapped_column(String(16))
    severity_proposed: Mapped[str | None] = mapped_column(String(8))
    severity_reason: Mapped[str | None] = mapped_column(Text)
    severity_set_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    severity_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Verbatim classifier output — kept even after a human corrects the finding (FR-20).
    original_ai_output: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A merged finding was folded into this one (US-10, FR-18); its history is in finding_reviews.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("findings.id", ondelete="SET NULL")
    )
    # The project context version the classifier was given (FR-105, migration 0011).
    context_version: Mapped[int | None]
    # Who found it (ADR-25, migration 0010a): the AI, a rule check (S5) or a person's concern
    # (US-56) — then who raised it, what they cite, and whether the AI and rules had missed it.
    source: Mapped[str] = mapped_column(String(16), default="ai", server_default="ai")
    raised_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    external_ref: Mapped[str | None] = mapped_column(String(200))
    ai_miss: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # The rule check that fired, for ``source = 'rule'`` (US-58, migration 0010b).
    rule_id: Mapped[str | None] = mapped_column(String(64))

    # Who decides, as resolved by the project's decision rules (US-57, migration 0010c);
    # refreshed at the item's next update, never retroactively.
    decision: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    candidate_pair: Mapped[CandidatePair | None] = relationship()
    requirement: Mapped[Requirement | None] = relationship()
    clarification: Mapped[Clarification | None] = relationship(
        back_populates="finding", passive_deletes=True
    )


class Clarification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The clarification question generated for a finding — 1:1 with findings (FR-22, FR-23)."""

    __tablename__ = "clarifications"

    finding_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), unique=True
    )
    question: Mapped[str] = mapped_column(Text)
    # Sprint 3 (US-09, migration 0006h): "owner" or "stakeholders", and how it was written.
    addressed_to: Mapped[str | None] = mapped_column(String(16))
    prompt_version: Mapped[str | None] = mapped_column(String(16))
    llm_model: Mapped[str | None] = mapped_column(String(80))
    # The thread reply it was posted as (posted requirements only).
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    finding: Mapped[Finding] = relationship(back_populates="clarification")


class AnalysisRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One analysis of a document (Sprint 2), a posted requirement (S3) or a change (S4).

        The orchestrator (``app.services.analysis_orchestrator``) creates it, advances ``status`` and
        counts pairs as they are classified, so the UI can say "38 of 40 pairs classified, 2 failed"
        instead of silently showing fewer findings (G1). Single-requirement checks are counted in
    ``checks_*``.
    """

    __tablename__ = "analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "pairs_total >= 0 AND pairs_done >= 0 AND pairs_failed >= 0 AND llm_calls >= 0"
            " AND checks_total >= 0 AND checks_done >= 0 AND checks_failed >= 0",
            name="counts_non_negative",
        ),
        Index("ix_analysis_runs_project_id_created_at", "project_id", "created_at"),
        Index("ix_analysis_runs_subject_id", "subject_id"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    scope: Mapped[AnalysisScope] = mapped_column(enum_column(AnalysisScope, "analysis_scope"))
    subject_id: Mapped[uuid.UUID]  # the document / requirement / change request analysed
    status: Mapped[AnalysisRunStatus] = mapped_column(
        enum_column(AnalysisRunStatus, "analysis_run_status"),
        default=AnalysisRunStatus.QUEUED,
        server_default=AnalysisRunStatus.QUEUED.value,
    )
    pairs_total: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    pairs_done: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    pairs_failed: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # Single-requirement checks (Ambiguous, Incomplete), counted the same way.
    checks_total: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    checks_done: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    checks_failed: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    llm_calls: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AnalysisWorkItem(Base):
    """A durable pair classification or single check in an analysis run (US-03, US-31)."""

    __tablename__ = "analysis_work_items"
    __table_args__ = (
        CheckConstraint("kind IN ('pair', 'check')", name="kind_values"),
        CheckConstraint("outcome IN ('done', 'failed')", name="outcome_values"),
        Index(
            "ix_analysis_work_items_pending",
            "next_dispatch_at",
            postgresql_where=text("outcome IS NULL"),
        ),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(5), primary_key=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    outcome: Mapped[str | None] = mapped_column(String(6))
    next_dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Dispatch position within the run, 0 first (ADR-38); NULL when no ranking ran.
    priority: Mapped[int | None]
