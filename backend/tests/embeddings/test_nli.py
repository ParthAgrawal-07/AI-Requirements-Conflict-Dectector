"""NLI cross-encoder ranking (Heet — US-05, NFR-37; ADR-30 §2, ADR-38): scores combine both
directions, the fused order is deterministic, scores are stored, and any failure keeps the old
order instead of stopping the analysis. No model is downloaded: the cross-encoder is faked."""

import sys
import types
import uuid
from collections.abc import Callable, Sequence
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.embeddings import nli
from app.embeddings.candidates import SIMILARITY_ONLY, generate_candidates
from app.embeddings.model import HashingEmbedder
from app.embeddings.nli import (
    CrossEncoderScorer,
    NliScore,
    combine,
    fused_order,
    get_pair_scorer,
    rank_pairs,
)
from app.embeddings.store import embed_document
from app.models import CandidatePair, Document, DocumentFormat, Project, Requirement, User

LABELS = {0: "contradiction", 1: "entailment", 2: "neutral"}


class FakeCrossEncoder:
    """Stands in for ``sentence_transformers.CrossEncoder``: P(contradiction) is high when the
    two texts share the word "timeout", P(entailment) when they are identical."""

    def __init__(self, name: str, device: str, labels: dict[int, str] = LABELS) -> None:
        self.name, self.device = name, device
        self.model = types.SimpleNamespace(config=types.SimpleNamespace(id2label=labels))
        self.calls: list[list[list[str]]] = []

    def predict(self, inputs: list[list[str]], **kwargs: Any) -> list[list[float]]:
        assert kwargs["apply_softmax"] is True
        self.calls.append(inputs)
        out = []
        for a, b in inputs:
            if a == b:
                out.append([0.0, 1.0, 0.0])
            elif "timeout" in a and "timeout" in b:
                out.append([0.8 if a < b else 0.6, 0.1, 0.1])  # direction matters
            else:
                out.append([0.1, 0.1, 0.8])
        return out


@pytest.fixture
def fake_encoder(monkeypatch: pytest.MonkeyPatch) -> list[FakeCrossEncoder]:
    made: list[FakeCrossEncoder] = []

    def build(name: str, device: str) -> FakeCrossEncoder:
        made.append(FakeCrossEncoder(name, device))
        return made[-1]

    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(CrossEncoder=build)
    )
    return made


class FixedScorer:
    version = "fixed-test"

    def __init__(self, scores: Callable[[str, str], NliScore]) -> None:
        self._scores = scores

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[NliScore]:
        return [self._scores(a, b) for a, b in pairs]


class BrokenScorer:
    version = "broken-test"

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[NliScore]:
        raise RuntimeError("model download failed")


# ── pure parts ──────────────────────────────────────────────────────────────────────────────
def test_contradiction_is_the_mean_and_entailment_the_smaller_direction() -> None:
    score = combine(
        {"contradiction": 0.8, "entailment": 0.9, "neutral": 0.0},
        {"contradiction": 0.4, "entailment": 0.3, "neutral": 0.3},
    )
    assert score.contradiction == pytest.approx(0.6)
    assert score.entailment == pytest.approx(0.3)


def test_fusion_puts_the_key_most_signals_rank_first_on_top() -> None:
    keys = ["a", "b", "c"]
    order = fused_order(
        keys,
        [
            {"a": 0.1, "b": 0.9, "c": 0.5},
            {"a": 0.2, "b": 0.8, "c": 0.9},
            {"a": 0.9, "b": 0.1, "c": 0.5},
        ],
    )
    assert order[0] in {"b", "c"} and order[-1] == "a"


def test_fusion_ties_keep_the_input_order() -> None:
    keys = ["x", "y", "z"]
    flat = dict.fromkeys(keys, 0.5)
    assert fused_order(keys, [flat, flat]) == keys
    assert fused_order([], [{}]) == []


def test_without_a_model_setting_there_is_no_scorer(monkeypatch: pytest.MonkeyPatch) -> None:
    get_pair_scorer.cache_clear()
    monkeypatch.setattr(
        nli, "get_settings", lambda: get_settings().model_copy(update={"nli_model": ""})
    )
    try:
        assert get_pair_scorer() is None
    finally:
        get_pair_scorer.cache_clear()


def test_a_model_setting_gives_a_cross_encoder_scorer(monkeypatch: pytest.MonkeyPatch) -> None:
    get_pair_scorer.cache_clear()
    settings = get_settings().model_copy(update={"nli_model": "team/nli-req-deberta-v2"})
    monkeypatch.setattr(nli, "get_settings", lambda: settings)
    try:
        scorer = get_pair_scorer()
        assert isinstance(scorer, CrossEncoderScorer)
        assert scorer.version == "nli-req-deberta-v2"
    finally:
        get_pair_scorer.cache_clear()


def test_the_scorer_reads_both_directions_once_and_loads_the_model_once(
    fake_encoder: list[FakeCrossEncoder],
) -> None:
    scorer = CrossEncoderScorer("local/model", batch_size=4)
    scores = scorer.score([("a timeout", "b timeout"), ("same", "same")])
    scorer.score([("x", "y")])

    assert len(fake_encoder) == 1 and fake_encoder[0].device == "cpu"
    assert fake_encoder[0].calls[0] == [
        ["a timeout", "b timeout"],
        ["same", "same"],
        ["b timeout", "a timeout"],
        ["same", "same"],
    ]
    assert scores[0].contradiction == pytest.approx(0.7)
    assert scores[1] == NliScore(contradiction=0.0, entailment=1.0)
    assert scorer.score([]) == []


def test_a_model_that_is_not_three_way_nli_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def build(name: str, device: str) -> FakeCrossEncoder:
        return FakeCrossEncoder(name, device, labels={0: "LABEL_0", 1: "LABEL_1"})

    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(CrossEncoder=build)
    )
    with pytest.raises(ValueError, match="not a 3-way NLI model"):
        CrossEncoderScorer("some/classifier").score([("a", "b")])


# ── against the database ────────────────────────────────────────────────────────────────────
@pytest.fixture
def pair_ids(db_session: Session, project: Project, user: User) -> list[uuid.UUID]:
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
    bodies = [
        "Requests shall timeout after 2 seconds.",
        "Requests may run 10 seconds before a timeout.",
        "Invoices are exported as PDF files every month.",
        "Invoices are exported as CSV files every week.",
    ]
    db_session.add_all(
        Requirement(document_id=document.id, project_id=project.id, body=body, order_index=i)
        for i, body in enumerate(bodies)
    )
    db_session.commit()
    embed_document(db_session, document.id, HashingEmbedder())
    result = generate_candidates(db_session, project.id, threshold=-1.0, signals=SIMILARITY_ONLY)
    assert len(result.pending) == 6
    return result.pending


def models(db: Session, ids: list[uuid.UUID]) -> list[str | None]:
    return list(db.scalars(select(CandidatePair.nli_model).where(CandidatePair.id.in_(ids))))


def timeout_conflict(a: str, b: str) -> NliScore:
    both = "timeout" in a and "timeout" in b
    return NliScore(contradiction=0.95 if both else 0.05, entailment=0.9 if both else 0.0)


def test_ranking_puts_the_likely_conflict_first_and_stores_the_scores(
    db_session: Session, pair_ids: list[uuid.UUID]
) -> None:
    ordered = rank_pairs(db_session, pair_ids, FixedScorer(timeout_conflict))

    assert ordered is not None and sorted(ordered) == sorted(pair_ids)
    top = db_session.get(CandidatePair, ordered[0])
    assert top is not None
    assert "timeout" in top.requirement_a.body and "timeout" in top.requirement_b.body
    assert top.nli_contradiction == pytest.approx(0.95) and top.nli_model == "fixed-test"
    assert set(models(db_session, pair_ids)) == {"fixed-test"}


def test_ranking_never_drops_a_pair_it_cannot_find(
    db_session: Session, pair_ids: list[uuid.UUID]
) -> None:
    missing = uuid.uuid4()
    ordered = rank_pairs(db_session, [*pair_ids, missing], FixedScorer(timeout_conflict))
    assert ordered is not None and ordered[-1] == missing and len(ordered) == 7


def test_a_failing_model_keeps_the_old_order_and_stores_nothing(
    db_session: Session, pair_ids: list[uuid.UUID], caplog: pytest.LogCaptureFixture
) -> None:
    assert rank_pairs(db_session, pair_ids, BrokenScorer()) is None
    assert set(models(db_session, pair_ids)) == {None}
    assert "RuntimeError" in caplog.text and "timeout" not in caplog.text  # no requirement text


def test_a_scorer_returning_the_wrong_count_is_ignored(
    db_session: Session, pair_ids: list[uuid.UUID]
) -> None:
    class Short(FixedScorer):
        def score(self, pairs: Sequence[tuple[str, str]]) -> list[NliScore]:
            return super().score(pairs)[:-1]

    assert rank_pairs(db_session, pair_ids, Short(timeout_conflict)) is None


def test_no_scorer_or_no_pairs_means_no_ranking(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nli, "get_pair_scorer", lambda: None)
    assert rank_pairs(db_session, [uuid.uuid4()]) is None
    assert rank_pairs(db_session, [], FixedScorer(timeout_conflict)) is None
