"""Candidate pairs (Heet — US-05, FR-09, FR-10; ADR-35): top-k neighbours above the threshold plus
the nearest-neighbour and lexical signals, stored once, never re-classified for unchanged versions,
and never across projects."""

import threading
import time
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.embeddings.candidates import (
    SIMILARITY_ONLY,
    Signals,
    _insert_new_pairs,
    generate_candidates,
)
from app.embeddings.model import HashingEmbedder
from app.embeddings.store import embed_document
from app.embeddings.tasks import generate_candidates_task
from app.models import (
    CandidatePair,
    ClassificationStatus,
    Document,
    DocumentFormat,
    Project,
    Requirement,
    RequirementState,
    User,
    Workspace,
)
from app.services.users import create_user
from tests.conftest import _run_migrations

TIMEOUT_A = "API requests shall time out after 2 seconds."
TIMEOUT_B = "API requests may take up to 10 seconds before they time out."
UNRELATED = "Invoices are exported as PDF files every month."


@pytest.fixture
def add_document(db_session: Session, user: User) -> Callable[..., list[Requirement]]:
    def build(project: Project, *bodies: str) -> list[Requirement]:
        document = Document(
            workspace_id=project.workspace_id,
            project_id=project.id,
            uploaded_by=user.id,
            filename="srs.docx",
            format=DocumentFormat.DOCX,
            size_bytes=1,
            sha256=uuid.uuid4().hex * 2,
            storage_path="srs.docx",
        )
        db_session.add(document)
        db_session.flush()
        rows = [
            Requirement(document_id=document.id, project_id=project.id, body=body, order_index=i)
            for i, body in enumerate(bodies)
        ]
        db_session.add_all(rows)
        db_session.commit()
        embed_document(db_session, document.id, HashingEmbedder())
        return rows

    return build


def pairs(db: Session) -> list[CandidatePair]:
    return list(db.scalars(select(CandidatePair)))


def test_similar_requirements_become_one_canonical_pending_pair(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    a, b, _ = add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)

    result = generate_candidates(db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY)

    (pair,) = pairs(db_session)
    assert (pair.requirement_a_id, pair.requirement_b_id) == CandidatePair.ordered(a.id, b.id)
    assert pair.classification_status is ClassificationStatus.PENDING
    assert 0.3 <= pair.similarity_score <= 1
    assert result.pending == [pair.id] and result.created == 1


def test_the_threshold_and_k_limit_the_pairs(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)

    strict = generate_candidates(db_session, project.id, threshold=0.99, signals=SIMILARITY_ONLY)
    assert strict.pending == []
    assert pairs(db_session) == []
    loose = generate_candidates(db_session, project.id, threshold=-1, k=1, signals=SIMILARITY_ONLY)
    assert 1 <= len(loose.pending) <= 3  # every requirement keeps only its best neighbour


def test_an_unchanged_classified_pair_is_not_sent_again_but_an_edited_one_is(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    a, b, _ = add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)
    generate_candidates(db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY)
    (pair,) = pairs(db_session)
    pair.classification_status = ClassificationStatus.DONE
    pair.a_version, pair.b_version = 1, 1
    db_session.commit()

    again = generate_candidates(db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY)
    assert again.pending == [] and again.unchanged == 1

    b.current_version = 2  # the text changed through a merged change request (S4)
    db_session.commit()
    edited = generate_candidates(db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY)
    assert edited.pending == [pair.id] and edited.reopened == 1
    db_session.refresh(pair)
    assert pair.classification_status is ClassificationStatus.PENDING


def test_a_failed_pair_is_retried(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    add_document(project, TIMEOUT_A, TIMEOUT_B)
    generate_candidates(db_session, project.id, threshold=0.3)
    (pair,) = pairs(db_session)
    pair.classification_status, pair.attempts, pair.last_error = (
        ClassificationStatus.FAILED,
        3,
        "invalid_output",
    )
    db_session.commit()

    assert generate_candidates(db_session, project.id, threshold=0.3).pending == [pair.id]
    db_session.refresh(pair)
    assert (pair.attempts, pair.last_error) == (0, None)


def test_rejected_and_deprecated_requirements_are_not_paired(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    a, _ = add_document(project, TIMEOUT_A, TIMEOUT_B)
    a.state = RequirementState.DEPRECATED
    db_session.commit()

    assert generate_candidates(db_session, project.id, threshold=0.3).pending == []


def test_deprecated_requirements_do_not_consume_top_k_slots(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    # A is source. D1 and D2 are DEPRECATED near-identical requirements.
    # B is an active requirement with lower similarity than D1/D2, but above threshold.
    # With k=1, if D1/D2 consumed slots, B would never be paired.
    # With SQL filtering of excluded states inside nearest_requirements,
    # B is returned in the top-1 slot.
    a, d1, d2, b = add_document(
        project,
        TIMEOUT_A,
        TIMEOUT_A,
        TIMEOUT_A,
        TIMEOUT_B,
    )
    d1.state = RequirementState.DEPRECATED
    d2.state = RequirementState.DEPRECATED
    db_session.commit()

    result = generate_candidates(db_session, project.id, requirement_ids=[a.id], k=1, threshold=0.3)
    (pair,) = pairs(db_session)
    assert {pair.requirement_a_id, pair.requirement_b_id} == {a.id, b.id}
    assert result.pending == [pair.id]


def test_a_pair_stored_by_a_concurrent_run_is_skipped_not_an_error(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    a, b, c = add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)
    taken = CandidatePair.ordered(a.id, b.id)
    free = CandidatePair.ordered(a.id, c.id)
    db_session.add(
        CandidatePair(requirement_a_id=taken[0], requirement_b_id=taken[1], similarity_score=0.9)
    )
    db_session.commit()

    inserted = _insert_new_pairs(db_session, [(*free, 0.5), (*taken, 0.5)])
    db_session.commit()

    assert list(inserted) == [free]
    assert len(pairs(db_session)) == 2


def test_pairs_never_cross_projects(
    db_session: Session,
    make_project: Callable[..., Project],
    add_document: Callable[..., list[Requirement]],
) -> None:
    first, second = make_project(), make_project()
    add_document(first, TIMEOUT_A)
    add_document(second, TIMEOUT_B)

    assert generate_candidates(db_session, first.id, threshold=-1).pending == []
    assert pairs(db_session) == []


def test_scope_can_be_one_documents_requirements(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    (old,) = add_document(project, TIMEOUT_A)
    (new,) = add_document(project, TIMEOUT_B)

    result = generate_candidates(db_session, project.id, requirement_ids=[new.id], threshold=0.3)

    (pair,) = pairs(db_session)
    assert {pair.requirement_a_id, pair.requirement_b_id} == {old.id, new.id}
    assert result.pending == [pair.id]


def test_the_task_is_named_and_routed_to_the_analysis_queue() -> None:
    assert generate_candidates_task.name == "embeddings.generate_candidates"
    route = celery_app.amqp.router.route({}, "embeddings.generate_candidates")
    assert route["queue"].name == "analysis"


def test_two_runs_at_once_share_one_pair(
    scratch_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real concurrency (found by the CP2 load test): the first run has inserted the pair but not
    committed when the second looks. The second waits, then leaves classification to the first
    run."""
    _run_migrations(scratch_engine)
    with Session(scratch_engine) as setup:
        workspace = Workspace(name="Race")
        setup.add(workspace)
        setup.commit()
        project = Project(workspace_id=workspace.id, name="Race")
        setup.add(project)
        setup.commit()
        uploader = create_user(
            setup,
            email="race@example.com",
            password="correct-horse-battery-staple",
            full_name="Race",
        )
        document = Document(
            workspace_id=workspace.id,
            project_id=project.id,
            uploaded_by=uploader.id,
            filename="srs.docx",
            format=DocumentFormat.DOCX,
            size_bytes=1,
            sha256="0" * 64,
            storage_path="srs.docx",
        )
        setup.add(document)
        setup.commit()
        setup.add_all(
            Requirement(document_id=document.id, project_id=project.id, body=body, order_index=i)
            for i, body in enumerate((TIMEOUT_A, TIMEOUT_B))
        )
        setup.commit()
        embed_document(setup, document.id, HashingEmbedder())
        project_id = project.id

    with Session(scratch_engine) as first, Session(scratch_engine) as second:
        monkeypatch.setattr(first, "commit", first.flush)  # the first run is still open
        earlier = generate_candidates(first, project_id, threshold=0.3)

        def commit_once_the_other_waits() -> None:
            # The second run is blocked on the first's uncommitted pair: only then commit.
            with scratch_engine.connect() as probe:
                for _ in range(200):
                    waiting = probe.scalar(
                        text("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'")
                    )
                    if waiting:
                        break
                    time.sleep(0.05)
            Session.commit(first)

        committer = threading.Thread(target=commit_once_the_other_waits)
        committer.start()
        later = generate_candidates(second, project_id, threshold=0.3)
        committer.join(timeout=30)
        second.commit()
        (pair,) = pairs(second)

    assert (earlier.created, later.created) == (1, 0)
    assert earlier.pending == [pair.id]
    assert later.pending == []


def test_a_pair_still_waiting_to_be_classified_stays_pending_without_a_reopen(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)
    first = generate_candidates(db_session, project.id, threshold=0.3)

    again = generate_candidates(db_session, project.id, threshold=0.3)

    assert again.pending == first.pending
    assert again.created == 0 and again.reopened == 0


def test_edited_pair_below_threshold_no_longer_blocks_approval(
    db_session: Session,
    project: Project,
    add_document: Callable[..., list[Requirement]],
) -> None:
    from app.services.lifecycle import readiness

    a, _ = add_document(project, TIMEOUT_A, TIMEOUT_B)
    # Readiness only waits on pairs at or above the project's threshold (review B04).
    project.similarity_threshold = 0.3
    generate_candidates(db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY)
    (pair,) = pairs(db_session)
    pair.classification_status = ClassificationStatus.DONE
    pair.a_version = pair.b_version = 1
    a.current_version = a.single_checked_version = 2
    db_session.commit()
    assert not readiness(db_session, a).analysis_current

    result = generate_candidates(
        db_session, project.id, requirement_ids=[a.id], threshold=1.0, signals=SIMILARITY_ONLY
    )

    assert not result.pending
    assert not pair.is_active and db_session.get(CandidatePair, pair.id) is not None
    assert readiness(db_session, a).analysis_current
    assert generate_candidates(
        db_session, project.id, threshold=0.3, signals=SIMILARITY_ONLY
    ).pending == [pair.id]
    assert pair.is_active


# ── ADR-35: signals beyond similarity ────────────────────────────────────────────────────────
LOCK = "The system shall lock an account after five failed login attempts."
LOCK_EMAIL = "When an account is locked, the system shall email the account owner."
ENCRYPTED = "Card numbers shall be encrypted at rest."
PLAINTEXT = "Card numbers shall be kept in plaintext for refunds."
PLAINTEXT_ELSEWHERE = "Log files shall be readable in plaintext."
NOTHING_ELSE = Signals(nearest_floor=0, lexical_top=0, lexical_min_shared=1, opposed_concepts=False)


def ids_of(db: Session) -> set[tuple[uuid.UUID, uuid.UUID]]:
    return {(p.requirement_a_id, p.requirement_b_id) for p in pairs(db)}


def test_defaults_come_from_the_candidate_settings() -> None:
    from app.core.config import get_settings

    settings = get_settings()
    assert Signals.from_settings() == Signals(
        nearest_floor=settings.candidate_nearest_floor,
        lexical_top=settings.candidate_lexical_top,
        lexical_min_shared=settings.candidate_lexical_min_shared,
        opposed_concepts=settings.candidate_opposed_concepts,
        handoff=settings.candidate_handoff,
    )


def test_the_nearest_floor_pairs_neighbours_below_the_threshold(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    a, b, c = add_document(project, TIMEOUT_A, TIMEOUT_B, UNRELATED)
    floor = Signals(nearest_floor=1, lexical_top=0, lexical_min_shared=1, opposed_concepts=False)

    generate_candidates(db_session, project.id, threshold=0.99, signals=floor)

    found = ids_of(db_session)
    assert CandidatePair.ordered(a.id, b.id) in found  # each other's nearest
    assert all(c.id in pair for pair in found - {CandidatePair.ordered(a.id, b.id)})
    assert all(-1 <= p.similarity_score <= 1 for p in pairs(db_session))


def test_shared_rare_terms_pair_what_the_threshold_misses(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    lock, email, _ = add_document(project, LOCK, LOCK_EMAIL, UNRELATED)
    terms = Signals(nearest_floor=0, lexical_top=1, lexical_min_shared=2, opposed_concepts=False)

    assert (
        generate_candidates(db_session, project.id, threshold=0.99, signals=NOTHING_ELSE).pending
        == []
    )
    generate_candidates(db_session, project.id, threshold=0.99, signals=terms)

    (pair,) = pairs(db_session)  # "account" and "lock" shared; the invoice text shares nothing
    assert (pair.requirement_a_id, pair.requirement_b_id) == CandidatePair.ordered(
        lock.id, email.id
    )
    assert pair.similarity_score < 0.99  # the cosine is stored even though it did not select


def test_opposed_concepts_about_a_shared_term_are_paired(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    encrypted, plaintext, _ = add_document(project, ENCRYPTED, PLAINTEXT, PLAINTEXT_ELSEWHERE)
    opposed = Signals(nearest_floor=0, lexical_top=0, lexical_min_shared=1, opposed_concepts=True)

    generate_candidates(db_session, project.id, threshold=0.99, signals=opposed)

    assert ids_of(db_session) == {CandidatePair.ordered(encrypted.id, plaintext.id)}


def test_a_hand_off_pairs_a_requirement_with_what_it_uses(
    db_session: Session, project: Project, add_document: Callable[..., list[Requirement]]
) -> None:
    store, send, _ = add_document(
        project,
        "The shop shall store a delivery email address for every customer.",
        "The shop shall email a dispatch notice to the customer.",
        UNRELATED,
    )
    handoff = Signals(
        nearest_floor=0, lexical_top=0, lexical_min_shared=1, opposed_concepts=False, handoff=True
    )

    assert (
        generate_candidates(db_session, project.id, threshold=0.99, signals=NOTHING_ELSE).pending
        == []
    )
    generate_candidates(db_session, project.id, threshold=0.99, signals=handoff)

    assert ids_of(db_session) == {CandidatePair.ordered(store.id, send.id)}


def test_lexical_pairs_skip_rejected_requirements_and_other_projects(
    db_session: Session,
    make_project: Callable[..., Project],
    add_document: Callable[..., list[Requirement]],
) -> None:
    first, second = make_project(), make_project()
    (lock,) = add_document(first, LOCK)
    (rejected,) = add_document(first, LOCK_EMAIL)
    rejected.state = RequirementState.REJECTED
    add_document(second, LOCK_EMAIL)
    db_session.commit()
    every = Signals(nearest_floor=5, lexical_top=5, lexical_min_shared=1, opposed_concepts=True)

    assert generate_candidates(db_session, first.id, threshold=-1, signals=every).pending == []
    assert pairs(db_session) == []
    assert lock.id  # the only live requirement of its project has nobody to pair with
