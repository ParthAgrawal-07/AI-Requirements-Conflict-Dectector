"""Dispatch order of an analysis run (Parth — US-03, US-05; ADR-38): with an NLI scorer the
pending pairs are sent best-ranked first and keep that order on resume; without one, or without
an LLM, nothing is ranked and the run behaves as before."""

import uuid
from collections.abc import Sequence

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.embeddings.model import HashingEmbedder
from app.embeddings.store import embed_document
from app.models import Document, DocumentFormat, DocumentStatus, Project, Requirement, User
from app.models.analysis import AnalysisWorkItem
from app.services import analysis_orchestrator as orchestrator

BODIES = [
    "API requests shall time out after 2 seconds.",
    "API requests may take up to 10 seconds before they time out.",
    "Invoices are exported as PDF files every month.",
    "Invoices are exported as CSV files every week.",
]


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, list[str]]] = []

    def __call__(self, name: str, args: list[str]) -> None:
        self.sent.append((name, args))

    def pair_order(self) -> list[uuid.UUID]:
        """Pair ids in the order they were sent, groups flattened."""
        out: list[uuid.UUID] = []
        for name, args in self.sent:
            if name == orchestrator.CLASSIFY_GROUP:
                out += [uuid.UUID(a) for a in args[2:]]
            elif name == orchestrator.CLASSIFY_PAIR:
                out.append(uuid.UUID(args[1]))
        return out


@pytest.fixture
def document(db_session: Session, project: Project, user: User) -> Document:
    document = Document(
        workspace_id=project.workspace_id,
        project_id=project.id,
        uploaded_by=user.id,
        filename="srs.docx",
        format=DocumentFormat.DOCX,
        size_bytes=1,
        sha256="2" * 64,
        storage_path="srs.docx",
        status=DocumentStatus.DONE,
    )
    db_session.add(document)
    db_session.flush()
    db_session.add_all(
        Requirement(document_id=document.id, project_id=project.id, body=body, order_index=i)
        for i, body in enumerate(BODIES)
    )
    db_session.commit()
    embed_document(db_session, document.id, HashingEmbedder())
    project.similarity_threshold = 0.0
    db_session.commit()
    return document


@pytest.fixture
def reverse_ranking(monkeypatch: pytest.MonkeyPatch) -> list[list[uuid.UUID]]:
    """A ranking that reverses the pairs it is given, so its effect is easy to see."""
    seen: list[list[uuid.UUID]] = []

    def rank(db: Session, pair_ids: Sequence[uuid.UUID]) -> list[uuid.UUID]:
        seen.append(list(pair_ids))
        return list(reversed(pair_ids))

    monkeypatch.setattr(orchestrator, "rank_pairs", rank)
    return seen


def group_size(monkeypatch: pytest.MonkeyPatch, size: int) -> None:
    settings = get_settings().model_copy(update={"llm_pair_group_size": size})
    monkeypatch.setattr(orchestrator, "get_settings", lambda: settings)


def priorities(db: Session) -> dict[uuid.UUID, int | None]:
    return {
        item.subject_id: item.priority
        for item in db.scalars(select(AnalysisWorkItem).where(AnalysisWorkItem.kind == "pair"))
    }


def test_ranked_pairs_are_sent_one_by_one_in_rank_order(
    db_session: Session,
    document: Document,
    reverse_ranking: list[list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    group_size(monkeypatch, 1)
    recorder = Recorder()
    run = orchestrator.start_document_run(
        db_session, document.id, llm_configured=True, dispatch=recorder
    )

    assert run is not None and len(reverse_ranking) == 1
    expected = list(reversed(reverse_ranking[0]))
    assert recorder.pair_order() == expected
    assert priorities(db_session) == {pair_id: i for i, pair_id in enumerate(expected)}


def test_the_group_holding_the_best_ranked_pair_is_sent_first(
    db_session: Session,
    document: Document,
    reverse_ranking: list[list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    group_size(monkeypatch, 2)
    recorder = Recorder()
    orchestrator.start_document_run(db_session, document.id, llm_configured=True, dispatch=recorder)

    best = reverse_ranking[0][-1]
    first_group = recorder.sent[0]
    assert first_group[0] == orchestrator.CLASSIFY_GROUP
    assert str(best) in first_group[1][2:]
    assert sorted(recorder.pair_order()) == sorted(reverse_ranking[0])  # nothing dropped


def test_without_a_scorer_pairs_have_no_priority(
    db_session: Session, document: Document, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(orchestrator, "rank_pairs", lambda db, ids: None)
    recorder = Recorder()
    orchestrator.start_document_run(db_session, document.id, llm_configured=True, dispatch=recorder)

    assert priorities(db_session) and set(priorities(db_session).values()) == {None}
    assert len(recorder.pair_order()) == len(priorities(db_session))


def test_without_an_llm_nothing_is_ranked(
    db_session: Session, document: Document, reverse_ranking: list[list[uuid.UUID]]
) -> None:
    orchestrator.start_document_run(
        db_session, document.id, llm_configured=False, dispatch=Recorder()
    )
    assert reverse_ranking == []
    assert set(priorities(db_session).values()) == {None}


def test_redispatch_keeps_the_rank_order(
    db_session: Session,
    document: Document,
    reverse_ranking: list[list[uuid.UUID]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    group_size(monkeypatch, 1)

    def unavailable(name: str, args: list[str]) -> bool:
        return False

    run = orchestrator.start_document_run(
        db_session, document.id, llm_configured=True, dispatch=unavailable
    )
    assert run is not None
    retried = Recorder()
    orchestrator.recover_analysis(db_session, llm_configured=True, dispatch=retried)

    assert retried.pair_order() == list(reversed(reverse_ranking[0]))
