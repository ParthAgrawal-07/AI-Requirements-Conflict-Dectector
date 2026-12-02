"""Compare pair prompt versions (Conflicting / Duplicate / Dependent) on benchmark v2 (NFR-21, US-05).

Builds the candidate pairs exactly as ``run_benchmark`` does (MiniLM, top-*k* 10, the threshold
given), for the planted SRS and for the posts, classifies each with the chosen pair prompt version
and the project context pack, and scores the three pair categories **on the candidates**: pairs
the pre-filter never proposes are the same for every prompt version, so they are left out of a
prompt comparison (``run_benchmark`` reports them as candidate recall). For Dependent it also
checks ``dependency_direction``.

Splits: a labelled pair keeps its label's split; an unlabelled candidate (truth "None", where false
positives come from) goes to ``dev`` or ``heldout`` by a hash of the pair, so both splits have
negatives. Tune on ``dev``; read ``heldout`` once.

Usage (from the repository root)::

    python eval/pair_prompt_eval.py --version v3 --split dev \\
        --llm replay:eval/reports/pair_v3_pack.json
    python eval/pair_prompt_eval.py --version v3 --split dev --llm live \\
        --record eval/reports/pair_v3_pack.json --json eval/reports/pair_v3_dev.json
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import run_benchmark as rb

from app.classification.classifier import Classifier
from app.classification.llm_client import LLMError
from app.classification.schemas import RequirementInput
from app.embeddings.model import SentenceTransformerEmbedder

CATEGORIES = ("Conflicting", "Duplicate", "Dependent")


def candidate_items(threshold: float) -> list[dict[str, Any]]:
    """Every candidate pair of both styles with its truth, split and labelled direction."""
    result: list[dict[str, Any]] = []
    for style in ("document", "post"):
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
        vectors = SentenceTransformerEmbedder().embed([data.text[i] for i in ids])
        sources = set(data.subjects) if style == "post" else None
        pairs = rb.candidates(ids, vectors, k=10, threshold=threshold, sources=sources)
        labels = {rb.key(lb.r1, lb.r2): lb for lb in data.labels if lb.r2}
        for a, b in sorted(pairs):
            label = labels.get((a, b))
            if label is not None:
                truth, split = label.category, label.split
                # labels read "r1 depends on r2"; prompts see the pair in sorted order as A, B
                direction = "A_depends_on_B" if label.r1 == a else "B_depends_on_A"
            else:
                truth, direction = "None", None
                digest = hashlib.sha256(f"{a}|{b}".encode()).digest()[0]
                split = "dev" if digest % 2 == 0 else "heldout"
            result.append(
                {"style": style, "a": a, "b": b, "text_a": data.text[a], "text_b": data.text[b],
                 "truth": truth, "split": split, "direction": direction}
            )
    return result


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for category in CATEGORIES:
        tp = sum(r["predicted"] == category == r["truth"] for r in rows)
        fp = sum(r["predicted"] == category != r["truth"] for r in rows)
        fn = sum(r["truth"] == category != r["predicted"] for r in rows)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result[category] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3),
        }
    found = [r for r in rows if r["truth"] == r["predicted"] == "Dependent"]
    result["dependent_direction_correct"] = f"{sum(r['dir'] == r['direction'] for r in found)}/{len(found)}"
    result["macro_f1"] = round(sum(result[c]["f1"] for c in CATEGORIES) / len(CATEGORIES), 3)
    result["confusion"] = dict(Counter(f"{r['truth']}->{r['predicted']}" for r in rows))
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    llm, recorder = rb.make_llm(args.llm, args.record)
    if llm is None:
        raise SystemExit("--llm none classifies nothing; use live or replay:<file>")
    classifier = Classifier(llm, pair_version=args.version)
    rows, failures = [], 0
    for item in candidate_items(args.threshold):
        if args.split != "all" and item["split"] != args.split:
            continue
        try:
            output = classifier.classify_pair(
                RequirementInput(id=item["a"], text=item["text_a"]),
                RequirementInput(id=item["b"], text=item["text_b"]),
                pack=rb.render_pack(brief, "\n".join((item["text_a"], item["text_b"]))),
            )
            predicted, direction = output.category, output.dependency_direction
        except LLMError:
            failures += 1
            predicted, direction = "None", None
        rows.append(
            {"style": item["style"], "pair": f"{item['a']}/{item['b']}", "truth": item["truth"],
             "predicted": predicted, "direction": item["direction"], "dir": direction}
        )
    if recorder is not None and args.record is not None:
        args.record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    return {
        "prompt_version": args.version,
        "split": args.split,
        "similarity_threshold": args.threshold,
        "candidates": len(rows),
        "llm_calls": llm.calls,
        "failed_items": failures,
        "scores": score(rows),
        "errors": [r for r in rows if r["predicted"] != r["truth"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", default="v2", help="pair prompt version (v2, v3, v4)")
    parser.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    parser.add_argument("--threshold", type=float, default=0.70)
    parser.add_argument("--llm", required=True, help="live | replay:<file>")
    parser.add_argument("--record", type=Path, default=None, help="save replies (live)")
    parser.add_argument("--json", type=Path, default=None, help="write the result here")
    args = parser.parse_args()
    result = run(args)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "errors"}, indent=2))


if __name__ == "__main__":
    main()
