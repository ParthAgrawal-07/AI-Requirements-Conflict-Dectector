"""Concern edge paths: an unknown requirement, a new pair scored from stored vectors and a map
announcement that fails after the concern is saved (Bansil — US-56, FR-97, NFR-37; ADR-25)."""

import logging
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.intake import concerns
from app.models import (
    CandidatePair,
    Embedding,
    Finding,
    FindingCategory,
    Issue,
    Project,
    Requirement,
    User,
)
from app.models.embedding import EMBEDDING_DIM
from app.services.access import AccessContext, Scope, build_access_context


@pytest.fixture(autouse=True)
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.realtime import bus

    monkeypatch.setattr(bus, "publish", lambda _event: None)


@pytest.fixture
def ctx(db_session: Session, user: User, project: Project) -> AccessContext:
    return build_access_context(db_session, user, Scope(project.workspace_id, project.id))


def unit(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    vector[index] = 1.0
    return vector


def test_a_requirement_of_another_project_is_refused(
    db_session: Session, ctx: AccessContext, project: Project
) -> None:
    with pytest.raises(BadRequestError) as error:
        concerns.raise_concern(db_session, ctx, project, category=FindingCategory.AMBIGUOUS,
                               requirement_ids=[uuid.uuid4()], explanation="Vague")  # fmt: skip
    assert error.value.code == "unknown_requirement"


def test_a_new_pair_is_scored_from_the_stored_vectors(
    db_session: Session, make_requirement: Callable[..., Requirement]
) -> None:
    a, b = make_requirement("A."), make_requirement("B.")
    db_session.add_all(
        [
            Embedding(requirement_id=a.id, vector=unit(0), model_version="t"),
            Embedding(requirement_id=b.id, vector=unit(0), model_version="t"),
        ]
    )
    db_session.commit()

    pair = concerns._pair(db_session, a, b)

    assert pair.similarity_score == pytest.approx(1.0)


def test_a_failed_map_delta_keeps_the_concern_and_its_issue(
    db_session: Session,
    ctx: AccessContext,
    project: Project,
    make_requirement: Callable[..., Requirement],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    a, b = make_requirement("A."), make_requirement("B.")
    real_publish = concerns.deltas.publish

    def publish(db: Session, project_id: uuid.UUID, change: object, **kw: object) -> None:
        if getattr(change, "kind", None) == "concern":
            raise RuntimeError("bus down")
        real_publish(db, project_id, change, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(concerns.deltas, "publish", publish)
    with caplog.at_level(logging.ERROR, logger="app.intake.concerns"):
        concern = concerns.raise_concern(
            db_session, ctx, project, category=FindingCategory.CONFLICTING,
            requirement_ids=[a.id, b.id], explanation="Contradicts the contract",
        )  # fmt: skip

    assert db_session.get(Finding, concern.finding.id) is not None
    assert db_session.scalar(select(Issue.id).where(Issue.finding_id == concern.finding.id))
    assert db_session.scalar(select(CandidatePair.id)) == concern.finding.candidate_pair_id
    assert f"Map delta for concern {concern.finding.id} failed" in caplog.text
