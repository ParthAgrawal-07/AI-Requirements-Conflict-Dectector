"""Edges of the embedding stage (Heet — FR-07, FR-08, FR-09, US-05, US-31) that the flow tests do
not reach: the production embedder's lazy load, the Celery wrappers, the fixture analyzer, and the
early returns for missing or empty inputs.
"""

import sys
import types
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embeddings import candidates as candidates_module
from app.embeddings import model as model_module
from app.embeddings import store as store_module
from app.embeddings import tasks as embedding_tasks
from app.embeddings.candidates import CandidateResult, generate_candidates
from app.embeddings.contract import FixtureAnalyzer, SimilarHint
from app.embeddings.incremental import embed_requirements
from app.embeddings.model import (
    BATCH_SIZE,
    MODEL_NAME,
    HashingEmbedder,
    SentenceTransformerEmbedder,
    get_embedder,
)
from app.embeddings.store import EmbedResult, configure_hnsw_scan, embed_document
from app.models import Embedding, Project, Requirement


class FakeModel:
    def __init__(self, name: str, device: str) -> None:
        self.args = (name, device)
        self.calls: list[dict[str, Any]] = []

    def encode(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        self.calls.append({"texts": texts, **kwargs})
        return [[1.0, 0.0] for _ in texts]


@pytest.fixture
def fake_sentence_transformers(monkeypatch: pytest.MonkeyPatch) -> list[FakeModel]:
    built: list[FakeModel] = []
    module = types.ModuleType("sentence_transformers")

    def factory(name: str, device: str) -> FakeModel:
        built.append(FakeModel(name, device))
        return built[-1]

    module.SentenceTransformer = factory  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return built


@pytest.mark.unit
class TestSentenceTransformerEmbedder:
    def test_no_texts_never_loads_the_model(
        self, fake_sentence_transformers: list[FakeModel]
    ) -> None:
        assert SentenceTransformerEmbedder().embed([]) == []
        assert fake_sentence_transformers == []

    def test_loads_once_on_cpu_and_encodes_normalised_batches(
        self, fake_sentence_transformers: list[FakeModel]
    ) -> None:
        embedder = SentenceTransformerEmbedder()
        assert embedder.embed(["a", "b"]) == [[1.0, 0.0], [1.0, 0.0]]
        assert embedder.embed(["c"]) == [[1.0, 0.0]]

        (model,) = fake_sentence_transformers
        assert model.args == (MODEL_NAME, "cpu")
        assert model.calls[0] == {
            "texts": ["a", "b"],
            "batch_size": BATCH_SIZE,
            "normalize_embeddings": True,
            "convert_to_numpy": True,
            "show_progress_bar": False,
        }
        assert len(model.calls) == 2

    def test_the_process_wide_embedder_is_the_production_one(self) -> None:
        get_embedder.cache_clear()
        try:
            first = get_embedder()
            assert isinstance(first, SentenceTransformerEmbedder)
            assert get_embedder() is first
        finally:
            get_embedder.cache_clear()


@pytest.mark.unit
class TestTasks:
    @pytest.fixture
    def session(self, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
        db = SimpleNamespace(document=None, ids=[])
        db.get = lambda _model, _id: db.document
        db.scalars = lambda _query: iter(db.ids)

        @contextmanager
        def scope() -> Iterator[SimpleNamespace]:
            yield db

        monkeypatch.setattr(embedding_tasks, "session_scope", scope)
        return db

    def test_embed_document_task_returns_the_requirement_count(
        self, session: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(model_module, "get_embedder", lambda: "embedder")
        seen: list[Any] = []

        def embed(_db: Any, doc_id: uuid.UUID, embedder: Any) -> EmbedResult:
            seen.append((doc_id, embedder))
            return EmbedResult(requirements=4, sections=2)

        monkeypatch.setattr(store_module, "embed_document", embed)
        doc = uuid.uuid4()
        assert embedding_tasks.embed_document_task.run(str(doc)) == 4
        assert seen == [(doc, "embedder")]

    def test_generate_candidates_task_for_a_missing_document(
        self, session: SimpleNamespace
    ) -> None:
        assert embedding_tasks.generate_candidates_task.run(str(uuid.uuid4())) == []

    def test_generate_candidates_task_returns_pending_ids(
        self, session: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project_id, r1, pending = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        session.document = SimpleNamespace(id=uuid.uuid4(), project_id=project_id)
        session.ids = [r1]
        seen: dict[str, Any] = {}

        def generate(
            _db: Any, pid: uuid.UUID, *, requirement_ids: list[uuid.UUID]
        ) -> CandidateResult:
            seen.update(project=pid, ids=requirement_ids)
            return CandidateResult(pending=[pending])

        monkeypatch.setattr(candidates_module, "generate_candidates", generate)
        assert embedding_tasks.generate_candidates_task.run(str(uuid.uuid4())) == [str(pending)]
        assert seen == {"project": project_id, "ids": [r1]}


@pytest.mark.unit
def test_the_fixture_analyzer_returns_its_canned_results() -> None:
    hints = [
        SimilarHint(requirement_id=uuid.uuid4(), label=f"REQ-{n}", similarity=0.9) for n in range(3)
    ]
    results: list[Any] = [object()]
    analyzer = FixtureAnalyzer(hints=hints, results=results)
    assert analyzer.similar(uuid.uuid4(), "text", k=2) == hints[:2]
    assert analyzer.analyse_text(uuid.uuid4(), "text") == results
    assert FixtureAnalyzer().similar(uuid.uuid4(), "x") == []


@pytest.mark.unit
class TestHnswScan:
    def test_other_databases_are_left_alone(self) -> None:
        executed: list[str] = []
        db = SimpleNamespace(
            get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="sqlite")),
            execute=lambda stmt: executed.append(str(stmt)),
        )
        configure_hnsw_scan(db, ef_search=80)  # type: ignore[arg-type]
        assert executed == []

    def test_older_pgvector_falls_back_to_a_wider_ef_search(self) -> None:
        executed: list[str] = []

        def execute(stmt: Any) -> None:
            if "iterative_scan" in str(stmt):
                raise RuntimeError("unrecognized configuration parameter")
            executed.append(str(stmt))

        @contextmanager
        def begin_nested() -> Iterator[None]:
            yield

        db = SimpleNamespace(
            get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql")),
            execute=execute,
            begin_nested=begin_nested,
        )
        configure_hnsw_scan(db, ef_search=80)  # type: ignore[arg-type]
        assert executed == ["SET LOCAL hnsw.ef_search = 80"]


class TestEarlyReturns:
    def test_embedding_a_deleted_document_does_nothing(self, db_session: Session) -> None:
        assert embed_document(db_session, uuid.uuid4(), HashingEmbedder()) == EmbedResult(0, 0)

    def test_no_requirements_to_embed(self, db_session: Session) -> None:
        assert embed_requirements(db_session, [], HashingEmbedder()) == 0

    def test_candidates_for_a_missing_project(self, db_session: Session) -> None:
        assert generate_candidates(db_session, uuid.uuid4()) == CandidateResult()

    def test_candidates_for_a_project_with_no_embedded_requirements(
        self, db_session: Session, project: Project
    ) -> None:
        assert generate_candidates(db_session, project.id) == CandidateResult()


def test_a_vector_from_an_older_model_is_replaced_in_place(
    db_session: Session, make_requirement: Callable[..., Requirement]
) -> None:
    requirement = make_requirement("The system shall export reports as PDF.")
    embed_requirements(db_session, [requirement.id], HashingEmbedder())
    (row,) = db_session.scalars(select(Embedding).where(Embedding.requirement_id == requirement.id))
    row.model_version = "older-model"
    db_session.commit()

    assert embed_requirements(db_session, [requirement.id], HashingEmbedder()) == 1
    db_session.refresh(row)
    assert row.model_version == HashingEmbedder.version
    assert embed_requirements(db_session, [requirement.id], HashingEmbedder()) == 0
