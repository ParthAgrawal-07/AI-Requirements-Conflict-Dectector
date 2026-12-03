"""Cross-encoder ranking of pending candidate pairs (Heet — US-05, NFR-37, NFR-38; ADR-30 §2,
ADR-38; ``eval/reports/nli_cross_encoder.md``, ``eval/reports/nli_budget_sim.md``).

A fine-tuned NLI cross-encoder (``nli-req-deberta-v2``) reads both requirements together and
gives P(contradiction) and P(entailment) in each direction. Two scores per pair:

* **contradiction** — the mean of the two directions (conflicts rank high);
* **entailment** — the *mutual* entailment, the smaller of the two (duplicates rank high).

:func:`rank_pairs` orders a run's pending pairs by a reciprocal-rank fusion of contradiction,
entailment and cosine similarity, so the pairs likeliest to be Conflicting or Duplicate are
classified first. That only matters when the LLM budget runs out mid-run; with budget for every
pair the findings are the same in any order. The ranking never drops a pair and never decides a
category (ADR-30 §2, DR-10): every pending pair is still classified.

Any failure (no model, a download error, bad output) leaves the order unchanged and is logged
without requirement text (AGENTS §6).
"""

import logging
import threading
import uuid
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.models import CandidatePair, Requirement

logger = logging.getLogger(__name__)

RRF_K = 60  # the usual reciprocal-rank-fusion constant, as in eval/budget_sim.py; not tuned
NLI_LABELS = frozenset({"contradiction", "entailment", "neutral"})

K = TypeVar("K", bound=Hashable)


@dataclass(frozen=True)
class NliScore:
    contradiction: float
    entailment: float


class PairScorer(Protocol):
    version: str

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[NliScore]:
        """One score per ``(a, b)`` text pair, in order."""
        ...


def combine(forward: Mapping[str, float], backward: Mapping[str, float]) -> NliScore:
    """The pair's scores from the label probabilities of A→B and B→A (``eval/nli_eval.derive``)."""
    return NliScore(
        contradiction=(forward["contradiction"] + backward["contradiction"]) / 2,
        entailment=min(forward["entailment"], backward["entailment"]),
    )


class CrossEncoderScorer:
    """The production scorer. The model loads on first use, once per process, on CPU."""

    def __init__(self, model_name: str, batch_size: int = 16) -> None:
        self._model_name = model_name
        self._batch_size = batch_size
        self.version = model_name.rstrip("/").rsplit("/", 1)[-1][:128]
        self._model: Any = None
        self._labels: dict[int, str] = {}
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                # Imported lazily, as in app.embeddings.model: torch is slow to import.
                from sentence_transformers import CrossEncoder

                model = CrossEncoder(self._model_name, device="cpu")
                labels = {
                    int(i): str(name).lower() for i, name in model.model.config.id2label.items()
                }
                if set(labels.values()) != NLI_LABELS:
                    raise ValueError(f"{self.version} is not a 3-way NLI model")
                self._model, self._labels = model, labels
        return self._model

    def score(self, pairs: Sequence[tuple[str, str]]) -> list[NliScore]:
        if not pairs:
            return []
        model = self._load()
        inputs = [list(pair) for pair in pairs] + [[b, a] for a, b in pairs]
        probs = model.predict(
            inputs, batch_size=self._batch_size, apply_softmax=True, show_progress_bar=False
        )
        rows = [{self._labels[j]: float(p) for j, p in enumerate(row)} for row in probs]
        return [combine(rows[i], rows[i + len(pairs)]) for i in range(len(pairs))]


@lru_cache
def get_pair_scorer() -> PairScorer | None:
    """The process-wide scorer, or ``None`` when ``NLI_MODEL`` is unset (tests override this)."""
    settings = get_settings()
    if not settings.nli_model:
        return None
    return CrossEncoderScorer(settings.nli_model, settings.nli_batch_size)


def fused_order(keys: Sequence[K], signals: Sequence[Mapping[K, float]]) -> list[K]:
    """``keys`` by reciprocal-rank fusion of ``signals`` (each: higher is likelier), best first.

    Ties keep the input order, so the result is deterministic."""
    fused = dict.fromkeys(keys, 0.0)
    for signal in signals:
        ranked = sorted(keys, key=lambda key: -signal[key])
        for rank, key in enumerate(ranked, 1):
            fused[key] += 1 / (RRF_K + rank)
    position = {key: i for i, key in enumerate(keys)}
    return sorted(keys, key=lambda key: (-fused[key], position[key]))


def rank_pairs(
    db: Session, pair_ids: Sequence[uuid.UUID], scorer: PairScorer | None = None
) -> list[uuid.UUID] | None:
    """Score the pairs, store the scores on them and return the ids best first.

    ``None`` when there is no scorer or scoring failed: the caller keeps its own order.
    Flushes but does not commit."""
    scorer = scorer if scorer is not None else get_pair_scorer()
    if scorer is None or not pair_ids:
        return None
    a, b = aliased(Requirement), aliased(Requirement)
    rows = db.execute(
        select(CandidatePair, a.body, b.body)
        .join(a, a.id == CandidatePair.requirement_a_id)
        .join(b, b.id == CandidatePair.requirement_b_id)
        .where(CandidatePair.id.in_(pair_ids))
    ).all()
    found = {pair.id: (pair, body_a, body_b) for pair, body_a, body_b in rows}
    ids = [pair_id for pair_id in pair_ids if pair_id in found]
    try:
        scores = scorer.score([(found[i][1], found[i][2]) for i in ids])
        if len(scores) != len(ids):
            raise ValueError(f"{len(scores)} scores for {len(ids)} pairs")
    except Exception as exc:  # the ranking must never stop an analysis (ADR-38)
        logger.warning("NLI ranking skipped for %d pairs: %s", len(ids), type(exc).__name__)
        return None
    by_id = dict(zip(ids, scores, strict=True))
    for pair_id, score in by_id.items():
        pair = found[pair_id][0]
        pair.nli_contradiction = score.contradiction
        pair.nli_entailment = score.entailment
        pair.nli_model = scorer.version
    db.flush()
    ordered = fused_order(
        ids,
        [
            {i: by_id[i].contradiction for i in ids},
            {i: by_id[i].entailment for i in ids},
            {i: found[i][0].similarity_score for i in ids},
        ],
    )
    return ordered + [pair_id for pair_id in pair_ids if pair_id not in found]
