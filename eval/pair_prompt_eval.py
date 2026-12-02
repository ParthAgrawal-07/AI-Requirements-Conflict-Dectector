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

``--mode group`` (NFR-28) asks every candidate pair that shares a requirement in one call, as the
app does (``app.classification.grouping``, ``Classifier.classify_against``), and reports the calls
next to the scores. ``--dry-run`` only counts calls and estimated prompt tokens, for both modes::

    python eval/pair_prompt_eval.py --mode group --threshold 0.60 --dry-run
    python eval/pair_prompt_eval.py --mode group --threshold 0.60 --split all --llm live \\
        --record eval/reports/group_v1_pack.json --json eval/reports/group_v1_all.json
"""

import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import run_benchmark as rb
from single_prompt_eval import make_llm

from app.classification.classifier import Classifier, GroupOutcome
from app.classification.grouping import plan_groups
from app.classification.llm_client import LLMError, LLMUnavailableError
from app.classification.prompting import build_group_messages, build_pair_messages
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
                 "truth": truth, "split": split, "direction": direction,
                 "similarity": round(pairs[(a, b)], 4)}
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


def groups_by_style(
    items: list[dict[str, Any]], size: int
) -> list[tuple[str, list[str], list[dict[str, Any]], dict[str, str]]]:
    """``(anchor, others, items, texts)`` per one-vs-many call, planned as the app plans them."""
    result = []
    for style in ("document", "post"):
        mine = [item for item in items if item["style"] == style]
        texts = {item["a"]: item["text_a"] for item in mine} | {
            item["b"]: item["text_b"] for item in mine
        }
        for group in plan_groups([(i, it["a"], it["b"]) for i, it in enumerate(mine)], size):
            result.append(
                (group.anchor, list(group.others), [mine[i] for i in group.pairs], texts)
            )
    return result


def dry_run(args: argparse.Namespace) -> dict[str, Any]:
    """Calls and estimated prompt tokens (4 characters a token) per mode — no model, no cost."""
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    items = candidate_items(args.threshold)

    def tokens(system: str, user: str) -> int:
        return (len(system) + len(user)) // 4

    pair_tokens = sum(
        tokens(*build_pair_messages(
            RequirementInput(id=it["a"], text=it["text_a"]),
            RequirementInput(id=it["b"], text=it["text_b"]),
            context_pack=rb.render_pack(brief, f"{it['text_a']}\n{it['text_b']}").text,
        ))
        for it in items
    )
    groups = groups_by_style(items, args.group_size)
    group_tokens = sum(
        tokens(*build_group_messages(
            RequirementInput(id=anchor, text=texts[anchor]),
            [RequirementInput(id=o, text=texts[o]) for o in others],
            context_pack=rb.render_pack(
                brief, "\n".join([texts[anchor], *(texts[o] for o in others)])
            ).text,
        ))
        for anchor, others, _, texts in groups
    )
    return {
        "similarity_threshold": args.threshold,
        "candidates": len(items),
        "labelled_issue_pairs_among_candidates": sum(it["truth"] != "None" for it in items),
        "pair_mode": {"calls": len(items), "prompt_tokens": pair_tokens},
        "group_mode": {
            "calls": len(groups),
            "prompt_tokens": group_tokens,
            "group_sizes": sorted((len(others) for _, others, _, _ in groups), reverse=True),
        },
    }


def classify_patiently(
    call: Any, wait: float, attempts: int
) -> GroupOutcome | None:
    """A rate-limited free tier answers 429 for a minute: wait and ask again, then give up (the
    run can be finished later with ``--llm resume:``)."""
    for attempt in range(attempts):
        try:
            outcome: GroupOutcome = call()
            return outcome
        except LLMUnavailableError:
            if attempt + 1 < attempts:
                time.sleep(wait)
        except LLMError:
            return None
    return None


def run_groups(args: argparse.Namespace) -> dict[str, Any]:
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    llm, recorder = make_llm(args.llm, args.record)
    classifier = Classifier(llm, pair_version=args.version)
    items = candidate_items(args.threshold)
    rows, failures, calls_by_group = [], 0, []
    for anchor, others, members, texts in groups_by_style(items, args.group_size):
        before = llm.calls
        outcome = classify_patiently(
            lambda: classifier.classify_against(
                RequirementInput(id=anchor, text=texts[anchor]),
                [RequirementInput(id=o, text=texts[o]) for o in others],
                pack=rb.render_pack(
                    brief, "\n".join([texts[anchor], *(texts[o] for o in others)])
                ),
            ),
            args.wait,
            args.attempts,
        )
        calls_by_group.append(llm.calls - before)
        for position, item in enumerate(members):
            output = outcome.results.get(position) if outcome is not None else None
            if output is None:
                failures += 1
                predicted, direction, confidence = "None", None, 0.0
            else:
                predicted, confidence = output.category, output.confidence
                direction = output.dependency_direction
                if direction is not None and anchor == item["b"]:  # verdict read anchor-first
                    direction = "B_depends_on_A" if direction == "A_depends_on_B" else "A_depends_on_B"
            rows.append(
                {"style": item["style"], "pair": f"{item['a']}/{item['b']}", "split": item["split"],
                 "similarity": item["similarity"], "truth": item["truth"], "predicted": predicted,
                 "confidence": confidence, "direction": item["direction"], "dir": direction,
                 "failed": output is None}
            )
        if recorder is not None and args.record is not None:  # after every call: resumable
            args.record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    chosen = [r for r in rows if args.split == "all" or r["split"] == args.split]
    result: dict[str, Any] = {
        "mode": "group",
        "group_size": args.group_size,
        "prompt_version": f"group-v1 (pair sections {args.version})",
        "split": args.split,
        "similarity_threshold": args.threshold,
        "candidates": len(chosen),
        "llm_calls": llm.calls,
        "groups": len(calls_by_group),
        "re_asks": sum(calls_by_group) - len(calls_by_group),
        "failed_items": failures,
        "scores": score(chosen),
    }
    if args.threshold < 0.70:  # the pairs a 0.70 threshold sends too, and the ones 0.60 adds
        result["scores_similarity_ge_0.70"] = score([r for r in chosen if r["similarity"] >= 0.70])
        result["scores_similarity_lt_0.70"] = score([r for r in chosen if r["similarity"] < 0.70])
    result["errors"] = [r for r in chosen if r["predicted"] != r["truth"]]
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.dry_run:
        return dry_run(args)
    if args.mode == "group":
        return run_groups(args)
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    llm, recorder = make_llm(args.llm, args.record)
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
    parser.add_argument("--llm", default=None, help="live | replay:<a.json,b.json> | resume:<file>")
    parser.add_argument("--mode", choices=["pair", "group"], default="pair",
                        help="one call per pair, or one per group sharing a requirement (NFR-28)")
    parser.add_argument("--group-size", type=int, default=10, help="pairs per call (group mode)")
    parser.add_argument("--dry-run", action="store_true", help="count calls and tokens, no model")
    parser.add_argument("--wait", type=float, default=65.0,
                        help="seconds to wait on a rate limit before asking again (group mode)")
    parser.add_argument("--attempts", type=int, default=4, help="tries per group on a rate limit")
    parser.add_argument("--record", type=Path, default=None, help="save replies (live / resume)")
    parser.add_argument("--json", type=Path, default=None, help="write the result here")
    args = parser.parse_args()
    result = run(args)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "errors"}, indent=2))


if __name__ == "__main__":
    main()
