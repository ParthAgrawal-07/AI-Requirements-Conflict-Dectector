"""Candidate pairs (Heet — US-05 task 5a groundwork, FR-09, FR-10; hybrid signals ADR-30, ADR-35).

The pre-filter decides which pairs are worth an LLM call. For each requirement in scope, a pair
with another live requirement of the same project is a candidate when **any** signal fires:

* **similar** — among its top-*k* neighbours with cosine similarity at least the project's
  ``similarity_threshold`` (FR-10, US-06);
* **nearest** — among its ``CANDIDATE_NEAREST_FLOOR`` nearest neighbours, whatever the
  similarity: a dependency or a reworded conflict shares the topic, not the wording, and is often
  a requirement's closest neighbour at 0.5;
* **lexical** — among its neighbours by shared rare terms, or stating an opposed concept about a
  shared term (``app.embeddings.lexical``);
* **hand-off** — one uses what the other establishes: a stored or configured value, a state, a
  capability, an artifact (``app.embeddings.handoff``; ``CANDIDATE_HANDOFF``). Reaches
  dependencies that share neither wording nor much topic.

Similarity and the other signals only *select* pairs — they never decide a category (US-05, DR-10).

Pairs are stored once in canonical order with their classification status (gap G1):

* a new pair is ``pending``;
* a pair already classified (``done``) for the **same requirement versions** is left alone —
  nobody pays twice for an unchanged pair;
* a pair whose requirements changed since, or that ``failed`` before, goes back to ``pending``.

Rejected and Deprecated requirements are not paired. :func:`generate_candidates` returns the ids
of the pending pairs, which the orchestrator hands to the classifier.

Recall matters more than precision here (the headline number, US-05): a conflict that never
becomes a candidate can never be found. ``eval/run_benchmark.py`` reports candidate recall on the
labelled pairs; conflicts no signal reaches are what US-58's rule checks complement.
"""

import logging
import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import Row, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.embeddings.handoff import handoffs
from app.embeddings.lexical import lexical_neighbours
from app.embeddings.store import configure_hnsw_scan, nearest_requirements
from app.models import (
    CandidatePair,
    ClassificationStatus,
    Embedding,
    Project,
    Requirement,
    RequirementState,
)

logger = logging.getLogger(__name__)

EXCLUDED_STATES = (RequirementState.REJECTED, RequirementState.DEPRECATED)


@dataclass
class CandidateResult:
    pending: list[uuid.UUID] = field(default_factory=list)  # to classify, in creation order
    created: int = 0
    reopened: int = 0  # requirements changed since they were classified, or a failure to retry
    unchanged: int = 0  # already classified for the current versions


@dataclass(frozen=True)
class Signals:
    """Which signals beyond **similar** select pairs (ADR-35); 0 / ``False`` switches one off."""

    nearest_floor: int
    lexical_top: int
    lexical_min_shared: int
    opposed_concepts: bool
    handoff: bool = False  # one uses what the other establishes (app.embeddings.handoff)

    @classmethod
    def from_settings(cls) -> "Signals":
        settings = get_settings()
        return cls(
            nearest_floor=settings.candidate_nearest_floor,
            lexical_top=settings.candidate_lexical_top,
            lexical_min_shared=settings.candidate_lexical_min_shared,
            opposed_concepts=settings.candidate_opposed_concepts,
            handoff=settings.candidate_handoff,
        )


SIMILARITY_ONLY = Signals(
    nearest_floor=0, lexical_top=0, lexical_min_shared=1, opposed_concepts=False
)

Pair = tuple[uuid.UUID, uuid.UUID]


def _nearest_pairs(
    db: Session,
    project_id: uuid.UUID,
    sources: Sequence[Row[uuid.UUID, list[float]]],
    *,
    k: int,
    min_similarity: float,
    signals: Signals,
) -> dict[Pair, float]:
    """Signals **similar** and **nearest**: one neighbour query per source."""
    best: dict[Pair, float] = {}
    for requirement_id, vector in sources:
        neighbours = nearest_requirements(
            db,
            project_id,
            list(vector),
            k=max(k, signals.nearest_floor),
            exclude={requirement_id},
            # In the query, not after it: filtering afterwards would return fewer than k.
            excluded_states=EXCLUDED_STATES,
            configure_hnsw=False,
        )
        for rank, neighbour in enumerate(neighbours):  # most similar first
            similar = rank < k and neighbour.similarity >= min_similarity
            if similar or rank < signals.nearest_floor:
                key = CandidatePair.ordered(requirement_id, neighbour.requirement_id)
                best[key] = max(best.get(key, -1.0), neighbour.similarity)
    return best


def _add_lexical_pairs(
    db: Session,
    project_id: uuid.UUID,
    sources: Sequence[Row[uuid.UUID, list[float]]],
    signals: Signals,
    best: dict[Pair, float],
) -> None:
    """Signals **lexical** and **hand-off**, against every live requirement of the project that
    has an embedding (the cosine is still stored for the pair, FR-09)."""
    rows = db.execute(
        select(Requirement.id, Requirement.body, Embedding.vector)
        .join(Embedding, Embedding.requirement_id == Requirement.id)
        .where(Requirement.project_id == project_id, Requirement.state.not_in(EXCLUDED_STATES))
        .order_by(Requirement.order_index, Requirement.id)
    ).all()
    texts = {row.id: row.body for row in rows}
    vectors = {row.id: list(row.vector) for row in rows}
    found = lexical_neighbours(
        texts,
        [row.id for row in sources],
        top=signals.lexical_top,
        min_shared=signals.lexical_min_shared,
        opposed=signals.opposed_concepts,
    )
    pairs = [(source, other) for source, other, _ in found]
    if signals.handoff:
        pairs += [(h.consumer, h.producer) for h in handoffs(texts, {row.id for row in sources})]
    for source, other in pairs:
        key = CandidatePair.ordered(source, other)
        if key not in best:
            best[key] = _cosine(vectors[source], vectors[other])


def _cosine(u: list[float], v: list[float]) -> float:
    norm = math.sqrt(sum(x * x for x in u)) * math.sqrt(sum(y * y for y in v))
    return sum(x * y for x, y in zip(u, v, strict=True)) / norm if norm else 0.0


def generate_candidates(
    db: Session,
    project_id: uuid.UUID,
    *,
    requirement_ids: list[uuid.UUID] | None = None,
    k: int | None = None,
    threshold: float | None = None,
    signals: Signals | None = None,
) -> CandidateResult:
    """Pair each requirement in scope (default: the whole project) with its candidate neighbours.

    ``k`` defaults to ``CANDIDATE_TOP_K``; ``threshold`` to the project's similarity threshold;
    ``signals`` to the ``CANDIDATE_*`` settings (:data:`SIMILARITY_ONLY` is the pre-ADR-35 rule).
    Commits once at the end.
    """
    project = db.get(Project, project_id)
    if project is None:
        return CandidateResult()
    k = k or get_settings().candidate_top_k
    min_similarity = project.similarity_threshold if threshold is None else threshold
    signals = signals or Signals.from_settings()

    query = (
        select(Requirement.id, Embedding.vector)
        .join(Embedding, Embedding.requirement_id == Requirement.id)
        .where(Requirement.project_id == project_id, Requirement.state.not_in(EXCLUDED_STATES))
        .order_by(Requirement.order_index, Requirement.id)
    )
    if requirement_ids is not None:
        query = query.where(Requirement.id.in_(requirement_ids))
    sources = db.execute(query).all()
    if not sources:
        return CandidateResult()

    # Configure HNSW scan once for the entire candidate generation run instead of
    # repeating SET LOCAL on every source requirement (reduces round-trips).
    configure_hnsw_scan(db, ef_search=max(40, (k + 1) * 5, 100))

    versions = {
        row.id: row.current_version
        for row in db.execute(
            select(Requirement.id, Requirement.current_version).where(
                Requirement.project_id == project_id
            )
        )
    }

    best = _nearest_pairs(
        db, project_id, sources, k=k, min_similarity=min_similarity, signals=signals
    )
    if signals.lexical_top or signals.opposed_concepts or signals.handoff:
        _add_lexical_pairs(db, project_id, sources, signals, best)

    result = CandidateResult()
    source_ids = [row.id for row in sources]
    existing = {}
    for stored in db.scalars(
        select(CandidatePair).where(
            or_(
                CandidatePair.requirement_a_id.in_(source_ids),
                CandidatePair.requirement_b_id.in_(source_ids),
            )
        )
    ):
        key = (stored.requirement_a_id, stored.requirement_b_id)
        if key in best:
            existing[key] = stored
        elif (stored.a_version, stored.b_version) != (versions.get(key[0]), versions.get(key[1])):
            # Retire obsolete work without deleting the pair or its audit/finding history.
            stored.is_active = False

    new_rows: list[tuple[uuid.UUID, uuid.UUID, float]] = []
    pending_keys: list[tuple[uuid.UUID, uuid.UUID]] = []

    for (a, b), similarity in best.items():
        similarity = min(1.0, max(-1.0, similarity))  # float noise on identical vectors
        pair = existing.get((a, b))
        if pair is None:
            new_rows.append((a, b, similarity))
            pending_keys.append((a, b))
            continue
        pair.is_active = True
        pair.similarity_score = similarity
        classified = (pair.a_version, pair.b_version)
        current = (versions.get(a), versions.get(b))
        if pair.classification_status is ClassificationStatus.DONE and classified == current:
            result.unchanged += 1
            continue
        if pair.classification_status is not ClassificationStatus.PENDING:
            pair.classification_status = ClassificationStatus.PENDING
            pair.attempts = 0
            pair.last_error = None
            result.reopened += 1
        pending_keys.append((a, b))

    inserted = _insert_new_pairs(db, new_rows)
    result.created = len(inserted)
    ids = {key: pair.id for key, pair in existing.items()} | inserted
    # A pair missing from ``ids`` was stored by a concurrent run, which classifies it.
    result.pending = [ids[key] for key in pending_keys if key in ids]
    db.commit()
    logger.info(
        "Candidates for project %s: %d new, %d reopened, %d unchanged",
        project_id,
        result.created,
        result.reopened,
        result.unchanged,
    )
    return result


def _insert_new_pairs(
    db: Session, rows: list[tuple[uuid.UUID, uuid.UUID, float]]
) -> dict[tuple[uuid.UUID, uuid.UUID], uuid.UUID]:
    """Insert ``(a, b, similarity)`` rows in one statement; return the ids this call created.

    Two documents of one project can be analysed at the same time, and both runs may find the
    same cross-document pair missing. ``ON CONFLICT DO NOTHING`` lets the second run skip it
    instead of failing its whole batch on the unique constraint. Rows go in key order so two
    such runs take the unique-index locks in the same order and cannot deadlock.
    """
    if not rows:
        return {}
    statement = (
        pg_insert(CandidatePair)
        .values(
            [
                {"requirement_a_id": a, "requirement_b_id": b, "similarity_score": similarity}
                for a, b, similarity in sorted(rows)
            ]
        )
        .on_conflict_do_nothing(index_elements=["requirement_a_id", "requirement_b_id"])
        .returning(CandidatePair.requirement_a_id, CandidatePair.requirement_b_id, CandidatePair.id)
    )
    return {(row.requirement_a_id, row.requirement_b_id): row.id for row in db.execute(statement)}
