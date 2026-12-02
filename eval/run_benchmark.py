"""Benchmark v2 runner (Abhyudit — US-05 accuracy, Sprint 2; CP1 report, Sprint 3: NFR-21, NFR-39,
US-09).

Runs the detection engine on the benchmark and scores it against the labels:

1. **Requirements** — ``--style document`` (default): ``ingest_document`` on
   ``srs_planted.docx`` (the same code the worker runs). ``--style post``: the 40 post-style
   requirements of ``posts.csv`` (component B), analysed against the planted SRS as their baseline,
   as a posted requirement is (US-31).
2. **Candidates** — the embedder plus top-*k* cosine neighbours above the threshold, the rule of
   ``app.embeddings.candidates`` computed exactly in memory (pgvector's HNSW is approximate, so the
   database can only do as well or slightly worse). Post style pairs each post with the baseline
   and the other posts. ``--candidates hybrid`` adds the app's ADR-35 signals (nearest
   neighbours whatever the similarity, shared rare terms, opposed concepts) and reports which
   signal reached each labelled pair; the default ``similarity`` keeps earlier reports
   reproducible.
3. **Classification** — ``app.classification.classifier.Classifier`` with the v2 prompts, for every
   candidate pair (Conflicting / Duplicate / Dependent) and every requirement analysed (Ambiguous
   / Incomplete), exactly as ``app.classification.tasks`` does. ``--context-pack on`` sends the
   project context (``brief.json``) rendered as ``ContextPackBuilder`` renders it (NFR-39).
4. **Scores** — candidate recall on labelled pairs, then precision, recall and F1 per category.
   A labelled pair that never became a candidate counts as a miss for its category (recall is the
   headline number, US-05).
5. **Clarifications** (``--clarify``) — a question for every Conflicting, Ambiguous and Incomplete
   finding, through the same generator as the app (``app.clarification.generator``); reports how
   many findings got a specific question (US-09 "done when").

Usage (from the repository root)::

    python eval/run_benchmark.py --embedder minilm --llm none                  # candidates, free
    python eval/run_benchmark.py --style post --embedder minilm --llm none
    python eval/run_benchmark.py --candidates hybrid --threshold 0.60 --llm none   # the app (ADR-35)
    python eval/run_benchmark.py --llm live --context-pack on --clarify \\
        --record eval/reports/cp1_doc_pack.json                               # GEMINI_API_KEY set
    python eval/run_benchmark.py --llm replay:eval/reports/cp1_doc_pack.json --context-pack on
    python eval/run_benchmark.py --llm resume:eval/reports/cp1_doc_pack.json --context-pack on \\
        --record eval/reports/cp1_doc_pack.json                    # fill in rate-limited gaps

``--record`` stores every model reply keyed by a hash of the prompt, so a run can be replayed and
re-scored without spending budget (the context pack changes the prompts: record each setting).
``--json`` writes the full result for the report.
"""

import argparse
import csv
import hashlib
import html
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.clarification import generator as clarify
from app.classification.classifier import Classifier
from app.classification.context_pack import ContextPack
from app.classification.llm_client import LLMClient, LLMError, LLMTransport
from app.classification.prompting import PROMPT_VERSION, SINGLE_PROMPT_VERSION
from app.classification.schemas import RequirementInput
from app.embeddings.candidates import SIMILARITY_ONLY, Signals
from app.embeddings.handoff import SIGNAL_HANDOFF, handoffs
from app.embeddings.lexical import lexical_neighbours
from app.ingestion import ingest_document
from app.models import FindingCategory

BENCHMARK = ROOT / "eval" / "benchmark_v2"
PAIR_CATEGORIES = ("Conflicting", "Duplicate", "Dependent")
SINGLE_CATEGORIES = ("Ambiguous", "Incomplete")
QUESTION_CATEGORIES = ("Conflicting", "Ambiguous", "Incomplete")


# ── inputs ──────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Label:
    r1: str
    r2: str | None
    category: str
    split: str


@dataclass(frozen=True)
class Post:
    id: str
    author: str
    group: str
    template: str
    text: str


def load_labels(path: Path, split: str | None) -> list[Label]:
    with path.open(encoding="utf-8") as handle:
        rows = [
            Label(row["r1"], row["r2"] or None, row["category"], row["split"])
            for row in csv.DictReader(handle)
        ]
    return [label for label in rows if split in (None, label.split)]


def load_posts(path: Path) -> list[Post]:
    with path.open(encoding="utf-8") as handle:
        return [
            Post(row["id"], row["author"], row["group"], row["template"], row["text"])
            for row in csv.DictReader(handle)
        ]


def key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


# ── the context pack, rendered as ContextPackBuilder renders a confirmed context ─────────────
def render_pack(brief: dict[str, Any], query_text: str) -> ContextPack:
    """Summary, actors and the glossary terms found in the text — what the app sends (US-60). The
    document sections the app adds are left out offline: the SRS *is* the analysed text here."""

    def esc(value: object) -> str:
        return html.escape(str(value), quote=True)

    parts = [f"Summary: {esc(brief['summary'])}"]
    if brief.get("actors"):
        parts.append("Actors: " + ", ".join(esc(actor) for actor in brief["actors"]))
    terms = [
        entry
        for entry in brief.get("glossary", [])
        if re.search(rf"(?<!\w){re.escape(entry['term'])}(?!\w)", query_text, re.IGNORECASE)
    ]
    if terms:
        parts.append(
            "\n".join(["Glossary:"] + [f"- {esc(t['term'])}: {esc(t['meaning'])}" for t in terms])
        )
    version = int(brief.get("version", 1))
    text = "\n".join([f'<project_context version="{version}">', *parts, "</project_context>"])
    return ContextPack(context_version=version, text=text)


# ── candidates (same rule as app.embeddings.candidates) ──────────────────────────────────────
def cosine(u: list[float], v: list[float]) -> float:
    dot = sum(x * y for x, y in zip(u, v, strict=True))
    norm = math.sqrt(sum(x * x for x in u)) * math.sqrt(sum(y * y for y in v))
    return dot / norm if norm else 0.0


def candidates(
    ids: list[str],
    vectors: list[list[float]],
    *,
    k: int,
    threshold: float,
    sources: set[str] | None = None,
    signals: Signals = SIMILARITY_ONLY,
    texts: dict[str, str] | None = None,
    reached_by: dict[tuple[str, str], set[str]] | None = None,
) -> dict[tuple[str, str], float]:
    """The app's candidate rule for each id in ``sources`` (default: every id): top-*k* above
    ``threshold`` (similar), the first ``signals.nearest_floor`` neighbours (nearest), and the
    lexical signals on ``texts`` (ADR-35). ``reached_by``, if given, collects each pair's signals."""
    best: dict[tuple[str, str], float] = {}
    vector_of = dict(zip(ids, vectors, strict=True))

    def add(pair: tuple[str, str], similarity: float, signal: str) -> None:
        best[pair] = max(best.get(pair, -1.0), similarity)
        if reached_by is not None:
            reached_by.setdefault(pair, set()).add(signal)

    for i, source in enumerate(ids):
        if sources is not None and source not in sources:
            continue
        scored = sorted(
            ((cosine(vectors[i], vectors[j]), ids[j]) for j in range(len(ids)) if j != i),
            reverse=True,
        )
        for rank, (similarity, other) in enumerate(scored[: max(k, signals.nearest_floor)]):
            if rank < k and similarity >= threshold:
                add(key(source, other), similarity, "similar")
            if rank < signals.nearest_floor:
                add(key(source, other), similarity, "nearest")
    if texts is not None and (signals.lexical_top or signals.opposed_concepts):
        chosen = [i for i in ids if sources is None or i in sources]
        for source, other, signal in lexical_neighbours(
            {i: texts[i] for i in ids},
            chosen,
            top=signals.lexical_top,
            min_shared=signals.lexical_min_shared,
            opposed=signals.opposed_concepts,
        ):
            add(key(source, other), cosine(vector_of[source], vector_of[other]), signal)
    if texts is not None and signals.handoff:
        for h in handoffs({i: texts[i] for i in ids}, sources):
            add(key(h.consumer, h.producer), cosine(vector_of[h.consumer], vector_of[h.producer]),
                SIGNAL_HANDOFF)  # fmt: skip
    return best


def candidate_signals(name: str) -> Signals:
    """``hybrid``: the app's ``CANDIDATE_*`` settings (ADR-35 plus the hand-off signal);
    ``hybrid-adr35``: the same without hand-off, the candidate set the 22 Nov recordings
    (``group_v2/v3_pack.json``) were made on, so they still replay; ``similarity``: before ADR-35."""
    if name == "hybrid":
        return Signals.from_settings()
    if name == "hybrid-adr35":
        return replace(Signals.from_settings(), handoff=False)
    return SIMILARITY_ONLY


# ── LLM transports for reproducible runs ────────────────────────────────────────────────────
def prompt_key(system: str, user: str) -> str:
    return hashlib.sha256(f"{system}\x00{user}".encode()).hexdigest()


@dataclass
class RecordingTransport:
    inner: LLMTransport
    replies: dict[str, str] = field(default_factory=dict)
    label: str = "recording"

    def send(self, system: str, user: str) -> str:
        cached = self.replies.get(prompt_key(system, user))  # resume: a recorded prompt is free
        if cached is not None:
            return cached
        return self._record(system, user, self.inner.send(system, user))

    def send_json(self, system: str, user: str) -> str:
        cached = self.replies.get(prompt_key(system, user))
        if cached is not None:
            return cached
        # The app asks for JSON mode (LLMClient.complete_json); a recorded run must too.
        send_json = getattr(self.inner, "send_json", self.inner.send)
        return self._record(system, user, send_json(system, user))

    def _record(self, system: str, user: str, reply: str) -> str:
        self.replies[prompt_key(system, user)] = reply
        self.label = str(getattr(self.inner, "label", self.label))
        return reply


@dataclass
class ReplayTransport:
    replies: dict[str, str]
    missing: int = 0
    label: str = "replay"

    def send(self, system: str, user: str) -> str:
        reply = self.replies.get(prompt_key(system, user))
        if reply is None:
            self.missing += 1
            raise LLMError("No recorded reply for this prompt (prompts changed since recording?)")
        return reply


def make_llm(spec: str, record: Path | None) -> tuple[LLMClient | None, RecordingTransport | None]:
    if spec == "none":
        return None, None
    if spec.startswith("replay:"):
        replies = json.loads(Path(spec.removeprefix("replay:")).read_text(encoding="utf-8"))
        return LLMClient(ReplayTransport(replies)), None
    if spec == "live" or spec.startswith("resume:"):
        from app.classification.budget import UnlimitedBudget
        from app.classification.llm_client import get_llm_client

        client = get_llm_client()
        if client is None:
            raise SystemExit("--llm live needs GEMINI_API_KEY (or GROQ_API_KEY), see .env.example")
        transport = client._transport  # the benchmark is not a project's budget
        if record is None:
            return LLMClient(transport, UnlimitedBudget()), None
        # resume:<file> reuses the replies recorded there and asks the model only for the rest
        # (items a rate limit cut off); everything is written to --record again.
        earlier = spec.removeprefix("resume:") if spec.startswith("resume:") else None
        replies = json.loads(Path(earlier).read_text(encoding="utf-8")) if earlier else {}
        recorder = RecordingTransport(transport, replies)
        return LLMClient(recorder, UnlimitedBudget()), recorder
    raise SystemExit(f"Unknown --llm {spec!r} (none | live | replay:<file> | resume:<file>)")


# ── scoring ─────────────────────────────────────────────────────────────────────────────────
@dataclass
class Scores:
    tp: Counter[str] = field(default_factory=Counter)
    fp: Counter[str] = field(default_factory=Counter)
    fn: Counter[str] = field(default_factory=Counter)

    def add(self, predicted: str, truth: str) -> None:
        if predicted == truth:
            if truth != "None":
                self.tp[truth] += 1
            return
        if predicted != "None":
            self.fp[predicted] += 1
        if truth != "None":
            self.fn[truth] += 1

    def row(self, category: str) -> dict[str, float | int]:
        tp, fp, fn = self.tp[category], self.fp[category], self.fn[category]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


@dataclass
class Corpus:
    text: dict[str, str]  # every requirement in play, by ID
    subjects: list[str]  # the ones being analysed (all of the SRS, or the posts)
    labels: list[Label]  # the selected split's
    # Pairs (sorted key) and requirements (ID) labelled in the *other* split. A split run still
    # analyses the whole SRS, so these get predictions; they are not scored at all — counting a
    # correct one as a false alarm would lower precision for a perfect classifier (review B20).
    other_split: set[object] = field(default_factory=set)


def corpus(args: argparse.Namespace) -> Corpus:
    extracted = [r for r in ingest_document(str(args.srs)).requirements if r.source_req_id]
    text = {r.source_req_id: r.raw_text for r in extracted if r.source_req_id}
    if args.style == "document":
        subjects, path = list(text), args.labels
    else:
        posts = load_posts(args.posts)
        text.update({post.id: post.text for post in posts})
        subjects, path = [post.id for post in posts], args.posts_labels
    every = load_labels(path, None)
    chosen = [label for label in every if args.split in (None, label.split)]
    other: set[object] = {
        key(label.r1, label.r2) if label.r2 else label.r1
        for label in every
        if args.split not in (None, label.split)
    }
    return Corpus(text, subjects, chosen, other)


def score(
    data: Corpus,
    predicted_pairs: dict[tuple[str, str], tuple[str, Any]],
    predicted_singles: dict[str, tuple[str, Any]],
) -> Scores:
    """Score predictions against the selected split's labels. A pair that was not a candidate
    counts as predicted None; a flag on an unlabelled item is a false alarm, unless the item is
    labelled in the other split (then it is out of this run's population)."""
    scores = Scores()
    pair_labels = {key(lb.r1, lb.r2): lb.category for lb in data.labels if lb.r2}
    for pair, truth in pair_labels.items():
        scores.add(predicted_pairs.get(pair, ("None", None))[0], truth)
    for pair, (predicted, _) in predicted_pairs.items():
        if pair not in pair_labels and pair not in data.other_split and predicted != "None":
            scores.fp[predicted] += 1  # flagged an unlabelled pair
    single_labels = {lb.r1: lb.category for lb in data.labels if not lb.r2}
    for requirement_id, (predicted, _) in predicted_singles.items():
        truth = single_labels.get(requirement_id)
        if truth is not None:
            scores.add(predicted, truth)
        elif predicted != "None" and requirement_id not in data.other_split:
            scores.fp[predicted] += 1
    return scores


def run(args: argparse.Namespace) -> dict[str, Any]:
    data = corpus(args)
    ids = list(data.text)

    if args.embedder in ("minilm", "bge"):
        from app.embeddings.model import BGE_SMALL, MODEL_NAME, SentenceTransformerEmbedder

        model = BGE_SMALL if args.embedder == "bge" else MODEL_NAME
        embedder: Any = SentenceTransformerEmbedder(model)
    else:
        from app.embeddings.model import HashingEmbedder

        embedder = HashingEmbedder()
    vectors = embedder.embed([data.text[i] for i in ids])
    sources = set(data.subjects) if args.style == "post" else None
    reached_by: dict[tuple[str, str], set[str]] = {}
    pairs = candidates(
        ids,
        vectors,
        k=args.k,
        threshold=args.threshold,
        sources=sources,
        signals=candidate_signals(args.candidates),
        texts=data.text,
        reached_by=reached_by,
    )

    pair_labels = {key(lb.r1, lb.r2): lb.category for lb in data.labels if lb.r2}
    issue_pairs = {p: c for p, c in pair_labels.items() if c != "None"}
    found = {p for p in issue_pairs if p in pairs}
    by_category = {
        category: {
            "labelled": sum(1 for c in issue_pairs.values() if c == category),
            "candidates": sum(1 for p, c in issue_pairs.items() if c == category and p in pairs),
        }
        for category in PAIR_CATEGORIES
    }
    brief = (
        json.loads(args.brief.read_text(encoding="utf-8")) if args.context_pack == "on" else None
    )
    result: dict[str, Any] = {
        "style": args.style,
        "context_pack": brief is not None,
        "prompt_version": PROMPT_VERSION,
        "single_prompt_version": args.single_prompt or SINGLE_PROMPT_VERSION,
        "embedder": getattr(embedder, "version", args.embedder),
        "k": args.k,
        "similarity_threshold": args.threshold,
        "split": args.split or "all",
        "requirements_analysed": len(data.subjects),
        "requirements_extracted": len(ids)
        if args.style == "document"
        else len(ids) - len(data.subjects),
        "labels": len(data.labels),
        "candidate_pairs": len(pairs),
        "candidate_recall": len(found) / len(issue_pairs) if issue_pairs else 0.0,
        "candidate_recall_by_category": by_category,
        "missed_by_prefilter": sorted(
            f"{a}–{b} ({c})" for (a, b), c in issue_pairs.items() if (a, b) not in pairs
        ),
        "candidates": args.candidates,
        "pairs_by_signal": dict(
            sorted(Counter(s for p in pairs for s in reached_by.get(p, ())).items())
        ),
        # labelled issue pairs that only a signal other than "similar" reached (ADR-35)
        "reached_only_by_new_signals": sorted(
            f"{a}–{b} ({c}: {', '.join(sorted(reached_by[(a, b)]))})"
            for (a, b), c in issue_pairs.items()
            if (a, b) in pairs and "similar" not in reached_by[(a, b)]
        ),
    }

    llm, recorder = make_llm(args.llm, args.record)
    if llm is None:
        return result

    def pack_for(*texts: str) -> ContextPack:
        return render_pack(brief, "\n".join(texts)) if brief is not None else ContextPack(None, "")

    classifier = Classifier(llm, single_version=args.single_prompt)
    failures = 0
    predicted_pairs: dict[tuple[str, str], tuple[str, Any]] = {}
    for a, b in sorted(pairs):
        try:
            output = classifier.classify_pair(
                RequirementInput(id=a, text=data.text[a]),
                RequirementInput(id=b, text=data.text[b]),
                pack=pack_for(data.text[a], data.text[b]),
            )
            predicted_pairs[(a, b)] = (output.category, output)
        except LLMError:
            failures += 1
            predicted_pairs[(a, b)] = ("None", None)

    predicted_singles: dict[str, tuple[str, Any]] = {}
    for requirement_id in data.subjects:
        try:
            output = classifier.classify_single(
                RequirementInput(id=requirement_id, text=data.text[requirement_id]),
                pack=pack_for(data.text[requirement_id]),
            )
            predicted_singles[requirement_id] = (output.category, output)
        except LLMError:
            failures += 1
            predicted_singles[requirement_id] = ("None", None)
    scores = score(data, predicted_pairs, predicted_singles)

    result["llm_calls"] = llm.calls
    result["failed_items"] = failures
    result["per_category"] = {c: scores.row(c) for c in (*PAIR_CATEGORIES, *SINGLE_CATEGORIES)}
    if args.clarify:
        result["clarifications"] = clarifications(
            llm, data, predicted_pairs, predicted_singles, pack_for
        )
    if recorder is not None and args.record is not None:
        args.record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    return result


def clarifications(
    llm: LLMClient,
    data: Corpus,
    pairs: dict[tuple[str, str], tuple[str, Any]],
    singles: dict[str, tuple[str, Any]],
    pack_for: Any,
) -> dict[str, dict[str, int]]:
    """One question per predicted Conflicting / Ambiguous / Incomplete finding, as the app asks
    it: how many got a specific question, per category (US-09)."""
    counts = {c: {"findings": 0, "questions": 0, "failed": 0} for c in QUESTION_CATEGORIES}
    items: list[tuple[str, list[str], Any]] = [
        (category, [a, b], output)
        for (a, b), (category, output) in sorted(pairs.items())
        if category in QUESTION_CATEGORIES
    ] + [
        (category, [rid], output)
        for rid, (category, output) in sorted(singles.items())
        if category in QUESTION_CATEGORIES
    ]
    for category, ids, output in items:
        counts[category]["findings"] += 1
        vague = list(getattr(output, "vague_terms", []) or [])
        system, user = clarify.render_messages(
            FindingCategory(category),
            output.rationale,
            [(i, data.text[i]) for i in ids],
            context_pack=pack_for(*(data.text[i] for i in ids)).text,
            vague_terms=vague,
            missing=list(getattr(output, "missing_information", []) or []),
        )
        try:
            question = clarify.ask(llm, system, user, ids, vague)
        except LLMError:
            question = None
        counts[category]["questions" if question is not None else "failed"] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--style", choices=["document", "post"], default="document")
    parser.add_argument("--srs", type=Path, default=BENCHMARK / "srs_planted.docx")
    parser.add_argument("--labels", type=Path, default=BENCHMARK / "labels.csv")
    parser.add_argument("--posts", type=Path, default=BENCHMARK / "posts.csv")
    parser.add_argument("--posts-labels", type=Path, default=BENCHMARK / "posts_labels.csv")
    parser.add_argument("--brief", type=Path, default=BENCHMARK / "brief.json")
    parser.add_argument("--context-pack", choices=["off", "on"], default="off")
    parser.add_argument("--split", choices=["dev", "heldout"], default=None)
    parser.add_argument("--embedder", choices=["minilm", "bge", "hashing"], default="minilm")
    parser.add_argument("--llm", default="none", help="none | live | replay:<file>")
    parser.add_argument(
        "--single-prompt",
        default=None,
        help="single-requirement prompt version (default: the app's); v2 replays the 7 Nov runs",
    )
    parser.add_argument("--record", type=Path, default=None, help="save replies (with live)")
    parser.add_argument("--clarify", action="store_true", help="also generate the questions")
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--threshold", type=float, default=0.75)
    parser.add_argument(
        "--candidates",
        choices=["similarity", "hybrid", "hybrid-adr35"],
        default="similarity",
        help="similarity: top-k above the threshold only, as every report before ADR-35; "
        "hybrid: the app's rule (ADR-35), use with --threshold 0.60",
    )
    parser.add_argument("--json", type=Path, default=None, help="write the result here")
    args = parser.parse_args()

    result = run(args)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
