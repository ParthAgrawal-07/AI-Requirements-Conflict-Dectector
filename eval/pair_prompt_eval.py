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

    python eval/pair_prompt_eval.py --version v2 --split dev \\
        --llm replay:eval/reports/final_doc_pack.json,eval/reports/final_post_pack.json
    python eval/pair_prompt_eval.py --version v3 --split dev --llm live \\
        --record eval/reports/pair_v3_pack.json --json eval/reports/pair_v3_dev.json

``--mode group`` (NFR-28) asks every candidate pair that shares a requirement in one call, as the
app does (``app.classification.grouping``, ``Classifier.classify_against``), and reports the calls
next to the scores. ``--dry-run`` only counts calls and estimated prompt tokens, for both modes::

    python eval/pair_prompt_eval.py --mode group --threshold 0.60 --dry-run
    python eval/pair_prompt_eval.py --mode group --threshold 0.60 --split all --llm live \\
        --record eval/reports/group_v1_pack.json --json eval/reports/group_v1_all.json

``--candidates hybrid`` selects pairs with the app's ADR-35 rule (similar, nearest, lexical) instead
of similarity alone, and ``--group-version`` picks the group prompt. Group mode then also reports
**end-to-end** scores over *every* labelled pair, as a reviewer would see the findings: a labelled
pair that no signal reached counts as a miss, and a rule check (US-58) that fires on a pair the AI
called None — or never saw — counts as a Conflicting finding, because the app stores it as one::

    python eval/pair_prompt_eval.py --mode group --candidates hybrid --group-version v2 \\
        --threshold 0.60 --split dev --llm live --record eval/reports/group_v2_pack.json

``--adjudicated <csv>`` also scores against proposed adjudications of unlabelled pairs (labelling
guide §10: findings on unlabelled items are adjudicated; precision is reported strict and
adjudicated). The strict scores stay the headline.
"""

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import run_benchmark as rb
from recall_by_layer import rule_hits
from single_prompt_eval import make_llm

from app.classification.classifier import Classifier, GroupOutcome, gate_dependent
from app.classification.grouping import plan_groups
from app.classification.llm_client import LLMError, LLMUnavailableError
from app.classification.prompting import (
    GROUP_PROMPT_VERSION,
    build_group_messages,
    build_pair_messages,
)
from app.classification.schemas import RequirementInput
from app.embeddings.candidates import SIMILARITY_ONLY, Signals
from app.embeddings.model import SentenceTransformerEmbedder

CATEGORIES = ("Conflicting", "Duplicate", "Dependent")
STYLES = ("document", "post")


def _style_corpus(style: str) -> rb.Corpus:
    return rb.corpus(
        argparse.Namespace(
            style=style,
            srs=rb.BENCHMARK / "srs_planted.docx",
            labels=rb.BENCHMARK / "labels.csv",
            posts=rb.BENCHMARK / "posts.csv",
            posts_labels=rb.BENCHMARK / "posts_labels.csv",
            split=None,
        )
    )


def unlabelled_split(a: str, b: str) -> str:
    """An unlabelled pair's split, by a hash of the pair, so both splits have negatives."""
    digest = hashlib.sha256(f"{a}|{b}".encode()).digest()[0]
    return "dev" if digest % 2 == 0 else "heldout"


def candidate_items(threshold: float, signals: Signals = SIMILARITY_ONLY) -> list[dict[str, Any]]:
    """Every candidate pair of both styles with its truth, split and labelled direction."""
    result: list[dict[str, Any]] = []
    for style in STYLES:
        data = _style_corpus(style)
        ids = list(data.text)
        vectors = SentenceTransformerEmbedder().embed([data.text[i] for i in ids])
        sources = set(data.subjects) if style == "post" else None
        pairs = rb.candidates(
            ids, vectors, k=10, threshold=threshold, sources=sources, signals=signals,
            texts=data.text,
        )  # fmt: skip
        labels = {rb.key(lb.r1, lb.r2): lb for lb in data.labels if lb.r2}
        for a, b in sorted(pairs):
            label = labels.get((a, b))
            if label is not None:
                truth, split = label.category, label.split
                # labels read "r1 depends on r2"; prompts see the pair in sorted order as A, B
                direction = "A_depends_on_B" if label.r1 == a else "B_depends_on_A"
            else:
                truth, direction, split = "None", None, unlabelled_split(a, b)
            result.append(
                {"style": style, "a": a, "b": b, "text_a": data.text[a], "text_b": data.text[b],
                 "truth": truth, "split": split, "direction": direction,
                 "similarity": round(pairs[(a, b)], 4), "labelled": label is not None}
            )
    return result


def end_to_end(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The findings a reviewer would see for every labelled pair and every flagged pair: the AI's
    verdict on candidates, a rule finding (Conflicting) where a rule fires and the AI said None
    or never saw the pair, and None for a labelled pair no layer reached."""
    by_pair = {(r["style"], *r["pair"].split("/")): r for r in rows}
    result: list[dict[str, Any]] = []
    for style in STYLES:
        data = _style_corpus(style)
        ids, subjects = list(data.text), set(data.subjects)
        every = [
            rb.key(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :]
            if style == "document" or a in subjects or b in subjects
        ]  # fmt: skip
        rules = rule_hits(data.text, every)
        labels = {rb.key(lb.r1, lb.r2): lb for lb in data.labels if lb.r2}
        for a, b in every:
            row, label = by_pair.get((style, a, b)), labels.get((a, b))
            if row is None and label is None and (a, b) not in rules:
                continue  # never flagged and not labelled: a true negative nobody counts
            ai = row["predicted"] if row is not None else "None"
            predicted = ai if ai != "None" else ("Conflicting" if (a, b) in rules else "None")
            result.append(
                {"style": style, "pair": f"{a}/{b}",
                 "split": label.split if label else unlabelled_split(a, b),
                 "truth": label.category if label else "None", "predicted": predicted,
                 "labelled": label is not None,
                 "layer": "ai" if ai != "None" else ("rules" if (a, b) in rules else
                                                     "candidate" if row else "not_reached")}
            )  # fmt: skip
    return result


def load_adjudications(path: Path | None) -> dict[tuple[str, str], tuple[str, str | None]]:
    """Proposed labels for unlabelled pairs (``r1,r2,category,...``; Dependent reads "r1 depends
    on r2"), keyed by sorted pair: the category and the direction in that order."""
    if path is None:
        return {}
    labels: dict[tuple[str, str], tuple[str, str | None]] = {}
    with path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            pair = rb.key(row["r1"], row["r2"])
            direction = None
            if row["category"] == "Dependent":
                direction = "A_depends_on_B" if row["r1"] == pair[0] else "B_depends_on_A"
            labels[pair] = (row["category"], direction)
    return labels


def adjudicated(
    rows: list[dict[str, Any]], labels: dict[tuple[str, str], tuple[str, str | None]]
) -> list[dict[str, Any]]:
    """``rows`` with the truth of adjudicated unlabelled pairs replaced (never a labelled one)."""
    result = []
    for row in rows:
        pair = rb.key(*row["pair"].split("/"))
        if not row["labelled"] and pair in labels:
            truth, direction = labels[pair]
            row = {**row, "truth": truth, "direction": direction}
        result.append(row)
    return result


def score(rows: list[dict[str, Any]], *, direction: bool = True) -> dict[str, Any]:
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
    if direction:
        found = [r for r in rows if r["truth"] == r["predicted"] == "Dependent"]
        right = sum(r["dir"] == r["direction"] for r in found)
        result["dependent_direction_correct"] = f"{right}/{len(found)}"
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
    items = candidate_items(args.threshold, rb.candidate_signals(args.candidates))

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
            version=args.group_version,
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
) -> tuple[GroupOutcome | None, bool]:
    """A rate-limited free tier answers 429 for a minute: wait and ask again, then give up (the
    run can be finished later with ``--llm resume:``). The flag says the provider stayed
    unavailable through every attempt — on a free tier, usually the daily quota."""
    for attempt in range(attempts):
        try:
            outcome: GroupOutcome = call()
            return outcome, False
        except LLMUnavailableError:
            if attempt + 1 < attempts:
                time.sleep(wait)
        except LLMError:
            return None, False
    return None, True


STOP_AFTER_UNAVAILABLE = 2  # groups in a row: stop asking, keep the recording, resume tomorrow


def run_groups(args: argparse.Namespace) -> dict[str, Any]:
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    llm, recorder = make_llm(args.llm, args.record)
    classifier = Classifier(llm, pair_version=args.version, group_version=args.group_version)
    items = candidate_items(args.threshold, rb.candidate_signals(args.candidates))
    rows, failures, calls_by_group = [], 0, []
    groups = groups_by_style(items, args.group_size)
    unavailable_in_a_row = 0
    for number, (anchor, others, members, texts) in enumerate(groups, 1):
        before = llm.calls
        if unavailable_in_a_row >= STOP_AFTER_UNAVAILABLE:
            outcome, unavailable = None, True
        else:
            outcome, unavailable = classify_patiently(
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
        unavailable_in_a_row = unavailable_in_a_row + 1 if unavailable else 0
        state = "answered" if outcome else "unavailable" if unavailable else "failed"
        print(f"group {number}/{len(groups)} {anchor}: {state}", file=sys.stderr, flush=True)
        calls_by_group.append(llm.calls - before)
        for position, item in enumerate(members):
            output = outcome.results.get(position) if outcome is not None else None
            if output is None:
                failures += 1
                predicted, direction, confidence = "None", None, 0.0
            else:
                if args.dependent_gate:  # as tasks._store_pair_result does (ADR-35)
                    output = gate_dependent(output, item["similarity"], args.threshold)
                predicted, confidence = output.category, output.confidence
                direction = output.dependency_direction
                if direction is not None and anchor == item["b"]:  # verdict read anchor-first
                    direction = "B_depends_on_A" if direction == "A_depends_on_B" else "A_depends_on_B"
            rows.append(
                {"style": item["style"], "pair": f"{item['a']}/{item['b']}", "split": item["split"],
                 "similarity": item["similarity"], "truth": item["truth"], "predicted": predicted,
                 "confidence": confidence, "direction": item["direction"], "dir": direction,
                 "failed": output is None, "labelled": item["labelled"]}
            )
        if recorder is not None and args.record is not None:  # after every call: resumable
            args.record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    chosen = [r for r in rows if args.split == "all" or r["split"] == args.split]
    result: dict[str, Any] = {
        "mode": "group",
        "group_size": args.group_size,
        "prompt_version": f"group-{args.group_version or GROUP_PROMPT_VERSION}",
        "candidates_rule": args.candidates,
        "dependent_gate": args.dependent_gate,
        "split": args.split,
        "similarity_threshold": args.threshold,
        "candidates": len(chosen),
        "llm_calls": llm.calls,
        "groups": len(calls_by_group),
        "re_asks": sum(calls_by_group) - len(calls_by_group),
        "failed_items": failures,
        "stopped_early": unavailable_in_a_row >= STOP_AFTER_UNAVAILABLE,
        "scores": score(chosen),
    }
    if args.threshold < 0.70:  # the pairs a 0.70 threshold sends too, and the ones 0.60 adds
        result["scores_similarity_ge_0.70"] = score([r for r in chosen if r["similarity"] >= 0.70])
        result["scores_similarity_lt_0.70"] = score([r for r in chosen if r["similarity"] < 0.70])
    system = [r for r in end_to_end(rows) if args.split == "all" or r["split"] == args.split]
    result["scores_end_to_end"] = score(system, direction=False)
    result["end_to_end_layers"] = dict(Counter(f"{r['truth']}:{r['layer']}" for r in system))
    adjudications = load_adjudications(args.adjudicated)
    if adjudications:
        result["scores_adjudicated"] = score(adjudicated(chosen, adjudications))
        result["scores_end_to_end_adjudicated"] = score(
            adjudicated(system, adjudications), direction=False
        )
    result["errors"] = [r for r in chosen if r["predicted"] != r["truth"]]
    result["end_to_end_errors"] = [r for r in system if r["predicted"] != r["truth"]]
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
    for item in candidate_items(args.threshold, rb.candidate_signals(args.candidates)):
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
    parser.add_argument("--version", default="v2", help="pair prompt version (v2 … v5)")
    parser.add_argument("--group-version", default=None,
                        help="group prompt version (default: the app's); v1 replays group_v1_pack")
    parser.add_argument("--candidates", choices=["similarity", "hybrid", "hybrid-adr35"],
                        default="similarity",
                        help="similarity alone (before ADR-35), the app's hybrid rule, or the hybrid "
                             "rule without hand-off (the set the 22 Nov recordings replay on)")
    parser.add_argument("--dependent-gate", action="store_true",
                        help="drop Dependent verdicts below --threshold, as the app does (ADR-35)")
    parser.add_argument("--adjudicated", type=Path, default=None,
                        help="CSV of proposed labels for unlabelled pairs (scored next to strict)")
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
    print(json.dumps({k: v for k, v in result.items() if not k.endswith("errors")}, indent=2))


if __name__ == "__main__":
    main()
