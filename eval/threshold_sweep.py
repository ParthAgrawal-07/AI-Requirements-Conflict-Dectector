"""Candidate recall against LLM cost, per embedding model and threshold (US-05, US-06, ADR-33).

For the document style (the planted SRS) and the post style (component B), embeds every
requirement once per model, then for each threshold counts the candidate pairs the pre-filter
would send to the classifier (the LLM cost) and the share of labelled issue pairs among them
(candidate recall), on the dev split, the held-out split and both. It also reports how well raw
similarity separates labelled issues from labelled non-issues (AUC). No LLM is called.

Candidates follow ``app.embeddings.candidates``: top-*k* cosine neighbours at or above the
threshold, computed exactly in memory (``run_benchmark.candidates``). Tune on ``dev``; read
``heldout`` as the check, never tune on it.

Usage (from the repository root)::

    python eval/threshold_sweep.py --json eval/reports/s6_embedding_threshold.json
    python eval/threshold_sweep.py --models minilm --k 10
"""

import argparse
import json
from pathlib import Path
from typing import Any

import run_benchmark as rb

from app.embeddings.model import BGE_SMALL, MODEL_NAME, SentenceTransformerEmbedder

MODELS = {"minilm": MODEL_NAME, "bge": BGE_SMALL}
THRESHOLDS = [round(0.40 + 0.05 * i, 2) for i in range(11)]  # 0.40 .. 0.90


def auc(positives: list[float], negatives: list[float]) -> float | None:
    """Probability that a labelled issue pair is more similar than a labelled non-issue pair."""
    if not positives or not negatives:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def sweep_style(style: str, models: list[str], k: int) -> dict[str, Any]:
    args = argparse.Namespace(
        style=style,
        srs=rb.BENCHMARK / "srs_planted.docx",
        labels=rb.BENCHMARK / "labels.csv",
        posts=rb.BENCHMARK / "posts.csv",
        posts_labels=rb.BENCHMARK / "posts_labels.csv",
        split=None,
    )
    data = rb.corpus(args)
    ids = list(data.text)
    sources = set(data.subjects) if style == "post" else None
    issues = {rb.key(lb.r1, lb.r2): lb.split for lb in data.labels if lb.r2 and lb.category != "None"}
    benign = [rb.key(lb.r1, lb.r2) for lb in data.labels if lb.r2 and lb.category == "None"]

    result: dict[str, Any] = {}
    for name in models:
        vectors = SentenceTransformerEmbedder(MODELS[name]).embed([data.text[i] for i in ids])
        by_id = dict(zip(ids, vectors, strict=True))
        similarity = {
            pair: rb.cosine(by_id[pair[0]], by_id[pair[1]])
            for pair in [*issues, *benign]
            if pair[0] in by_id and pair[1] in by_id
        }
        positives = [similarity[p] for p in issues if p in similarity]
        negatives = [similarity[p] for p in benign if p in similarity]
        rows = []
        for threshold in THRESHOLDS:
            pairs = rb.candidates(ids, vectors, k=k, threshold=threshold, sources=sources)
            row: dict[str, Any] = {"threshold": threshold, "candidates": len(pairs)}
            for split in ("dev", "heldout"):
                wanted = [p for p, s in issues.items() if s == split]
                row[f"recall_{split}"] = (
                    round(sum(p in pairs for p in wanted) / len(wanted), 3) if wanted else None
                )
            row["recall_all"] = round(sum(p in pairs for p in issues) / len(issues), 3)
            rows.append(row)
        result[name] = {
            "model": MODELS[name],
            "issue_pairs": len(issues),
            "non_issue_pairs": len(negatives),
            "auc_issue_vs_non_issue": round(a, 3) if (a := auc(positives, negatives)) else None,
            "sweep": rows,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--models", nargs="+", choices=sorted(MODELS), default=sorted(MODELS))
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--json", type=Path, default=None, help="write the result here")
    args = parser.parse_args()

    result = {style: sweep_style(style, args.models, args.k) for style in ("document", "post")}
    for style, by_model in result.items():
        for name, data in by_model.items():
            print(f"\n{style} / {name}: AUC {data['auc_issue_vs_non_issue']}")
            print("threshold  candidates  recall dev  heldout  all")
            for row in data["sweep"]:
                print(
                    f"{row['threshold']:9.2f}  {row['candidates']:10d}  "
                    f"{row['recall_dev']!s:>10}  {row['recall_heldout']!s:>7}  "
                    f"{row['recall_all']:.3f}"
                )
    if args.json:
        args.json.write_text(json.dumps({"k": args.k, **result}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
