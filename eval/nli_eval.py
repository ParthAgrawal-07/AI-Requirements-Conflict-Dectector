"""Zero-shot NLI cross-encoder on benchmark v2 — is it worth a candidate signal? (exploratory;
open decision "Advanced ML/DL depth", ADR-30 §2, ADR-35, DR-10, NFR-37).

An NLI cross-encoder reads both requirements together and returns P(contradiction), P(entailment)
and P(neutral). This script measures, without any LLM call and without touching the app, how well
those probabilities separate the labelled pairs of benchmark v2:

* **Conflicting** — score ``contradiction``: the mean of P(contradiction) over (A, B) and (B, A).
* **Duplicate** — score ``mutual_entailment``: min(P(entailment | A→B), P(entailment | B→A)); a
  duplicate entails in both directions, a refinement in one.
* **Baseline** — the MiniLM cosine similarity the app already has, on the same pairs.

Strict labels: every pair not labelled with the target category is a negative, unlabelled pairs
included. An unlabelled pair goes to ``dev`` or ``heldout`` by the same hash as
``pair_prompt_eval``. Nothing is tuned here, so both splits are printed; once a threshold or a
model is chosen from these numbers, choose it on ``dev`` and read ``heldout`` once.

Three questions, three sections of the output:

1. **Separation** — ROC AUC and average precision per category, NLI against similarity.
2. **Ranking within the candidates** — if candidates were sent in score order, how many would
   have to be sent before every labelled conflict is (a cap that ranks by NLI instead of
   similarity). Never a filter: ADR-30 forbids a signal vetoing a pair.
3. **A new signal (S7)** — with ``--pairs all``, the labelled issue pairs the hybrid candidates
   miss, their NLI score, and how many extra pairs a P(contradiction) threshold would add.

Usage (from the repository root, inside the backend image, which has torch)::

    docker run --rm -v "$PWD":/repo -w /repo \\
        -v "$HOME/.cache/huggingface":/home/app/.cache/huggingface \\
        --entrypoint python ai-requirements-conflict-dectector-backend \\
        eval/nli_eval.py --pairs all --json eval/reports/nli_zero_shot.json

    python eval/nli_eval.py --scores eval/reports/nli_zero_shot.json   # re-score, no model run
"""

import argparse
import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import run_benchmark as rb
from pair_prompt_eval import STYLES, _style_corpus, unlabelled_split

from app.embeddings.model import SentenceTransformerEmbedder

DEFAULT_MODEL = "cross-encoder/nli-deberta-v3-base"
THRESHOLD = 0.60  # the app's default similarity threshold (ADR-34)
ROUTING = (0.50, 0.85)  # the cut-offs commonly suggested for NLI routing, measured, not adopted
S7_THRESHOLDS = (0.30, 0.50, 0.70, 0.85, 0.95)
SPLITS = ("dev", "heldout", "all")


# ── pairs ───────────────────────────────────────────────────────────────────────────────────
def build_rows(population: str) -> list[dict[str, Any]]:
    """Every pair of both styles that the population names, with its truth, split, similarity
    and whether the app's hybrid rule (ADR-35) makes it a candidate."""
    rows: list[dict[str, Any]] = []
    embedder = SentenceTransformerEmbedder()
    for style in STYLES:
        data = _style_corpus(style)
        ids = list(data.text)
        vectors = embedder.embed([data.text[i] for i in ids])
        vector_of = dict(zip(ids, vectors, strict=True))
        sources = set(data.subjects) if style == "post" else None
        reached_by: dict[tuple[str, str], set[str]] = {}
        hybrid = rb.candidates(
            ids, vectors, k=10, threshold=THRESHOLD, sources=sources,
            signals=rb.candidate_signals("hybrid-adr35"), texts=data.text, reached_by=reached_by,
        )  # fmt: skip
        if population == "all":
            subjects = data.subjects if style == "post" else ids
            pairs = sorted({rb.key(s, o) for s in subjects for o in ids if o != s})
        else:
            pairs = sorted(hybrid)
        labels = {rb.key(lb.r1, lb.r2): lb for lb in data.labels if lb.r2}
        for a, b in pairs:
            label = labels.get((a, b))
            rows.append(
                {"style": style, "a": a, "b": b, "text_a": data.text[a], "text_b": data.text[b],
                 "truth": label.category if label else "None",
                 "split": label.split if label else unlabelled_split(a, b),
                 "similarity": round(rb.cosine(vector_of[a], vector_of[b]), 4),
                 "candidate": (a, b) in hybrid,
                 "signals": sorted(reached_by.get((a, b), ()))}
            )  # fmt: skip
    return rows


# ── the cross-encoder ───────────────────────────────────────────────────────────────────────
def nli_scores(rows: list[dict[str, Any]], model_name: str, batch_size: int) -> None:
    """Adds ``p_ab`` / ``p_ba`` (label → probability) and the two derived scores to each row."""
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(model_name, device="cpu")
    id2label = {int(i): name.lower() for i, name in model.model.config.id2label.items()}
    if not {"contradiction", "entailment", "neutral"} <= set(id2label.values()):
        raise SystemExit(f"{model_name} is not a 3-way NLI model: labels {id2label}")
    forward = [(r["text_a"], r["text_b"]) for r in rows]
    backward = [(r["text_b"], r["text_a"]) for r in rows]
    probs = model.predict(
        forward + backward, batch_size=batch_size, apply_softmax=True, show_progress_bar=True
    )
    for i, row in enumerate(rows):
        row["p_ab"] = {id2label[j]: round(float(p), 4) for j, p in enumerate(probs[i])}
        row["p_ba"] = {id2label[j]: round(float(p), 4) for j, p in enumerate(probs[i + len(rows)])}
        derive(row)


def derive(row: dict[str, Any]) -> None:
    row["contradiction"] = round((row["p_ab"]["contradiction"] + row["p_ba"]["contradiction"]) / 2, 4)
    row["mutual_entailment"] = min(row["p_ab"]["entailment"], row["p_ba"]["entailment"])


# ── metrics ─────────────────────────────────────────────────────────────────────────────────
def roc_auc(scores: list[float], positive: list[bool]) -> float:
    """Mann–Whitney U: the chance a random positive outscores a random negative (ties count ½)."""
    pos = [s for s, p in zip(scores, positive, strict=True) if p]
    neg = [s for s, p in zip(scores, positive, strict=True) if not p]
    if not pos or not neg:
        return math.nan
    wins = sum(1.0 if x > y else 0.5 if x == y else 0.0 for x in pos for y in neg)
    return wins / (len(pos) * len(neg))


def average_precision(scores: list[float], positive: list[bool]) -> float:
    ranked = sorted(zip(scores, positive, strict=True), key=lambda t: -t[0])
    total, hits, ap = sum(positive), 0, 0.0
    for rank, (_, is_pos) in enumerate(ranked, start=1):
        if is_pos:
            hits += 1
            ap += hits / rank
    return ap / total if total else math.nan


def sent_until_all_found(rows: list[dict[str, Any]], score: str, category: str) -> int | None:
    """How many pairs, sent in descending ``score`` order, until every ``category`` pair is sent."""
    ranked = sorted(rows, key=lambda r: -r[score])
    last = [i for i, r in enumerate(ranked, start=1) if r["truth"] == category]
    return last[-1] if last else None


def in_split(rows: Iterable[dict[str, Any]], split: str) -> list[dict[str, Any]]:
    return [r for r in rows if split == "all" or r["split"] == split]


def fmt(value: float) -> str:
    return "—" if math.isnan(value) else f"{value:.3f}"


# ── report ──────────────────────────────────────────────────────────────────────────────────
def report(rows: list[dict[str, Any]], model_name: str, population: str) -> dict[str, Any]:
    out: dict[str, Any] = {"model": model_name, "pairs": population, "n_pairs": len(rows)}
    lines = [f"# NLI cross-encoder — {model_name}", "",
             f"{len(rows)} pairs ({population}); hybrid candidates at threshold {THRESHOLD}.", ""]  # fmt: skip

    # 1. separation
    lines += ["## 1. Separation (strict labels)", "",
              "| split | category | positives | pairs | AUC NLI | AUC similarity | AP NLI | AP similarity |",
              "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    out["separation"] = []
    for population_name, subset in (("all pairs", rows), ("candidates", [r for r in rows if r["candidate"]])):
        if population == "candidates" and population_name == "all pairs":
            continue
        for split in SPLITS:
            chosen = in_split(subset, split)
            for category, score in (("Conflicting", "contradiction"), ("Duplicate", "mutual_entailment")):
                positive = [r["truth"] == category for r in chosen]
                entry = {
                    "population": population_name, "split": split, "category": category,
                    "positives": sum(positive), "pairs": len(chosen),
                    "auc_nli": roc_auc([r[score] for r in chosen], positive),
                    "auc_similarity": roc_auc([r["similarity"] for r in chosen], positive),
                    "ap_nli": average_precision([r[score] for r in chosen], positive),
                    "ap_similarity": average_precision([r["similarity"] for r in chosen], positive),
                }  # fmt: skip
                out["separation"].append(entry)
                lines.append(
                    f"| {split} ({population_name}) | {category} | {entry['positives']} | "
                    f"{entry['pairs']} | {fmt(entry['auc_nli'])} | {fmt(entry['auc_similarity'])} | "
                    f"{fmt(entry['ap_nli'])} | {fmt(entry['ap_similarity'])} |"
                )

    # routing cut-offs, on candidates
    candidates = [r for r in rows if r["candidate"]]
    lines += ["", "## 2. P(contradiction) cut-offs on the candidates (measured, not proposed)", "",
              "| split | cut-off | flagged | true conflicts flagged | conflicts | precision | recall |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    out["cutoffs"] = []
    for split in SPLITS:
        chosen = in_split(candidates, split)
        conflicts = sum(r["truth"] == "Conflicting" for r in chosen)
        for cut in ROUTING:
            flagged = [r for r in chosen if r["contradiction"] > cut]
            tp = sum(r["truth"] == "Conflicting" for r in flagged)
            precision = tp / len(flagged) if flagged else math.nan
            recall = tp / conflicts if conflicts else math.nan
            out["cutoffs"].append({"split": split, "cutoff": cut, "flagged": len(flagged), "tp": tp,
                                   "conflicts": conflicts, "precision": precision, "recall": recall})  # fmt: skip
            lines.append(f"| {split} | > {cut} | {len(flagged)} | {tp} | {conflicts} | "
                         f"{fmt(precision)} | {fmt(recall)} |")  # fmt: skip

    # ranking within candidates
    lines += ["", "## 3. Ranking the candidates — pairs sent before every labelled pair is sent", "",
              "| style | category | candidates | by similarity | by NLI |", "|---|---|---|---|---|"]  # fmt: skip
    out["ranking"] = []
    for style in STYLES:
        chosen = [r for r in candidates if r["style"] == style]
        for category, score in (("Conflicting", "contradiction"), ("Duplicate", "mutual_entailment")):
            by_sim = sent_until_all_found(chosen, "similarity", category)
            by_nli = sent_until_all_found(chosen, score, category)
            out["ranking"].append({"style": style, "category": category, "candidates": len(chosen),
                                   "by_similarity": by_sim, "by_nli": by_nli})  # fmt: skip
            lines.append(f"| {style} | {category} | {len(chosen)} | {by_sim} | {by_nli} |")

    # S7: pairs the hybrid rule misses
    if population == "all":
        missed = [r for r in rows if not r["candidate"] and r["truth"] != "None"]
        lines += ["", "## 4. A new signal (S7) — labelled pairs the hybrid candidates miss", "",
                  "| pair | truth | split | similarity | P(contradiction) | mutual entailment |",
                  "|---|---|---|---|---|---|"]  # fmt: skip
        for r in sorted(missed, key=lambda r: -r["contradiction"]):
            lines.append(f"| {r['a']}/{r['b']} | {r['truth']} | {r['split']} | {r['similarity']:.2f} | "
                         f"{r['contradiction']:.3f} | {r['mutual_entailment']:.3f} |")  # fmt: skip
        outside = [r for r in rows if not r["candidate"]]
        lines += ["", "| P(contradiction) > | extra pairs it would add | labelled conflicts among them |",
                  "|---|---|---|"]  # fmt: skip
        out["s7"] = []
        for cut in S7_THRESHOLDS:
            added = [r for r in outside if r["contradiction"] > cut]
            hits = sum(r["truth"] == "Conflicting" for r in added)
            out["s7"].append({"cutoff": cut, "added": len(added), "conflicts": hits})
            lines.append(f"| {cut} | {len(added)} | {hits} |")
        out["missed_by_hybrid"] = [
            {k: r[k] for k in ("style", "a", "b", "truth", "split", "similarity", "contradiction",
                               "mutual_entailment")}
            for r in missed
        ]  # fmt: skip

    # every labelled conflict, so the misses can be read
    conflicts = sorted((r for r in rows if r["truth"] == "Conflicting"), key=lambda r: r["contradiction"])
    lines += ["", "## 5. Every labelled conflict, lowest P(contradiction) first", "",
              "| pair | split | candidate | similarity | P(c) A→B | P(c) B→A | mean |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in conflicts:
        lines.append(f"| {r['a']}/{r['b']} | {r['split']} | {'yes' if r['candidate'] else 'no'} | "
                     f"{r['similarity']:.2f} | {r['p_ab']['contradiction']:.3f} | "
                     f"{r['p_ba']['contradiction']:.3f} | {r['contradiction']:.3f} |")  # fmt: skip
    out["markdown"] = "\n".join(lines)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--pairs", choices=["candidates", "all"], default="candidates")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--scores", type=Path, default=None, help="re-score a saved --json run")
    parser.add_argument("--json", type=Path, default=None, help="write rows, scores and metrics")
    parser.add_argument("--markdown", type=Path, default=None, help="write the report")
    args = parser.parse_args()

    if args.scores:
        saved = json.loads(args.scores.read_text(encoding="utf-8"))
        rows, model_name, population = saved["rows"], saved["model"], saved["pairs"]
    else:
        rows, model_name, population = build_rows(args.pairs), args.model, args.pairs
        nli_scores(rows, model_name, args.batch_size)

    result = report(rows, model_name, population)
    print(result["markdown"])
    if args.markdown:
        args.markdown.write_text(result["markdown"] + "\n", encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps({**result, "rows": rows}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
