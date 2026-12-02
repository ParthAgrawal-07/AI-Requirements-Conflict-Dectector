"""Compare single-requirement prompt versions (Ambiguous / Incomplete) on benchmark v2 (NFR-21, US-07).

Classifies every requirement of the planted SRS and every post (component B) on its own, as
``app.classification.tasks`` does, with the chosen prompt version and the project context pack, and
scores Ambiguous and Incomplete against the labels. Prompts are built exactly as ``run_benchmark``
builds them, so the replies it recorded replay here for free.

Splits: a labelled requirement keeps its label's split. An unlabelled one — its truth is "None",
and it is where false positives come from — is assigned to ``dev`` or ``heldout`` by a hash of its
ID, so both splits have negatives and the held-out check is honest. Tune on ``dev``; read
``heldout`` once.

Usage (from the repository root)::

    # v2, re-scored for free from the live run's recordings
    python eval/single_prompt_eval.py --version v2 --split dev \\
        --llm replay:eval/reports/final_doc_pack.json,eval/reports/final_post_pack.json
    # v3, live (Groq or Gemini key in .env), recorded so it can be replayed afterwards
    python eval/single_prompt_eval.py --version v3 --split dev --llm live \\
        --record eval/reports/single_v3_pack.json --json eval/reports/single_v3_dev.json
"""

import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import run_benchmark as rb

from app.classification.budget import UnlimitedBudget
from app.classification.classifier import Classifier
from app.classification.llm_client import LLMClient, LLMError, LLMUnavailableError
from app.classification.schemas import RequirementInput

CATEGORIES = ("Ambiguous", "Incomplete")


def items() -> list[tuple[str, str, str, str]]:
    """``(id, text, truth, split)`` for every requirement and post."""
    doc = argparse.Namespace(
        style="post",  # the post corpus holds the SRS requirements and the posts
        srs=rb.BENCHMARK / "srs_planted.docx",
        labels=rb.BENCHMARK / "labels.csv",
        posts=rb.BENCHMARK / "posts.csv",
        posts_labels=rb.BENCHMARK / "posts_labels.csv",
        split=None,
    )
    data = rb.corpus(doc)
    labels = {
        lb.r1: (lb.category, lb.split)
        for path in (rb.BENCHMARK / "labels.csv", rb.BENCHMARK / "posts_labels.csv")
        for lb in rb.load_labels(path, None)
        if not lb.r2
    }
    result = []
    for rid, text in data.text.items():
        truth, split = labels.get(rid, ("None", None))
        if split is None:
            split = "dev" if hashlib.sha256(rid.encode()).digest()[0] % 2 == 0 else "heldout"
        result.append((rid, text, truth, split))
    return result


def make_llm(spec: str, record: Path | None) -> tuple[LLMClient, rb.RecordingTransport | None]:
    if spec.startswith("replay:"):
        replies: dict[str, str] = {}
        for path in spec.removeprefix("replay:").split(","):
            replies.update(json.loads(Path(path).read_text(encoding="utf-8")))
        return LLMClient(rb.ReplayTransport(replies), UnlimitedBudget()), None
    llm, recorder = rb.make_llm(spec, record)
    if llm is None:
        raise SystemExit("--llm none cannot classify")
    return llm, recorder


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
    flagged = [r for r in rows if r["predicted"] != "None"]
    right = [r["confidence"] for r in flagged if r["predicted"] == r["truth"]]
    wrong = [r["confidence"] for r in flagged if r["predicted"] != r["truth"]]
    result["macro_f1"] = round(sum(result[c]["f1"] for c in CATEGORIES) / len(CATEGORIES), 3)
    result["confusion"] = dict(Counter(f"{r['truth']}->{r['predicted']}" for r in rows))
    result["mean_confidence"] = {
        "correct_flags": round(sum(right) / len(right), 3) if right else None,
        "wrong_flags": round(sum(wrong) / len(wrong), 3) if wrong else None,
    }
    return result


def run(args: argparse.Namespace) -> dict[str, Any]:
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    llm, recorder = make_llm(args.llm, args.record)
    classifier = Classifier(llm, single_version=args.version)
    rows, failures, unavailable_in_a_row = [], 0, 0
    for rid, text, truth, split in items():
        if args.split != "all" and split != args.split:
            continue
        output = None
        # A free tier answers 429 for a minute: wait and ask again; after two items in a row stay
        # unavailable (usually the daily quota), stop asking and keep the recording for --llm resume.
        for attempt in range(args.attempts if unavailable_in_a_row < 2 else 0):
            try:
                output = classifier.classify_single(
                    RequirementInput(id=rid, text=text), pack=rb.render_pack(brief, text)
                )
                break
            except LLMUnavailableError:
                if attempt + 1 < args.attempts:
                    time.sleep(args.wait)
            except LLMError:
                break
        unavailable_in_a_row = 0 if output is not None else unavailable_in_a_row + 1
        if output is not None:
            predicted, confidence = output.category, output.confidence
            terms = output.vague_terms or output.missing_information
        else:
            failures += 1
            predicted, confidence, terms = "None", 0.0, []
        rows.append(
            {"id": rid, "truth": truth, "predicted": predicted, "confidence": confidence,
             "terms": terms[:3]}
        )
        if recorder is not None and args.record is not None:  # after every call: resumable
            args.record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    return {
        "prompt_version": args.version,
        "split": args.split,
        "items": len(rows),
        "llm_calls": llm.calls,
        "failed_items": failures,
        "scores": score(rows),
        "errors": [r for r in rows if r["predicted"] != r["truth"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", default="v2", help="single prompt version (v2, v3)")
    parser.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    parser.add_argument("--llm", required=True, help="live | replay:<a.json,b.json> | resume:<file>")
    parser.add_argument("--record", type=Path, default=None, help="save replies (live / resume)")
    parser.add_argument("--json", type=Path, default=None, help="write the result here")
    parser.add_argument("--wait", type=float, default=65.0, help="seconds to wait on a rate limit")
    parser.add_argument("--attempts", type=int, default=4, help="tries per item on a rate limit")
    args = parser.parse_args()
    result = run(args)
    if args.json:
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    summary = {k: v for k, v in result.items() if k != "errors"}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
