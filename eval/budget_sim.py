"""Budget simulation: does ordering the candidates by an NLI score keep more real findings when
only part of them can be classified? (exploratory; ADR-30 §2 caps, ADR-34, ADR-35, NFR-38;
``eval/reports/nli_cross_encoder.md`` §7).

Today every hybrid candidate is classified (no cap is built), so ordering changes nothing. It
matters when a budget binds: the free-tier quota runs out mid-analysis, or the per-run cap of
ADR-30 is built. This script asks, with **no LLM call**: if only the first N% of each analysis's
candidates were sent, in a given order, what would a reviewer end up with?

1. **Verdicts** — the recorded group-v3 run (``group_v3_pack.json``) is replayed exactly as
   ``accuracy_hybrid.md`` §9 does (hybrid candidates, threshold 0.60, Dependent gate), giving the
   LLM's verdict on every candidate.
2. **Orders** — candidates of each analysis (the planted SRS; the posts) ranked by: similarity,
   fine-tuned v2 P(contradiction), zero-shot P(contradiction), "v2 conflict or zero-shot
   duplicate" (max of the two), a reciprocal-rank fusion of v2, zero-shot duplicate and
   similarity, and random (mean of 50 shuffles).
3. **Budgets** — the first 25 / 50 / 75 / 100% of each order are "sent": they keep their recorded
   verdict; the rest are never classified. Rule checks (US-58) run on every pair regardless, as in
   the app. Scored end to end and strict, as ``pair_prompt_eval`` scores (dev and held-out).
4. **Calls** — the sent pairs are grouped as the app groups them (one-vs-many, 10 a call).

Caveat: a pair's verdict is taken from the group it was recorded in. Sending fewer pairs builds
different groups, and the model might answer a pair differently in another group (run-to-run
variance on this benchmark is about one pair per category). An estimate, not a replay.

Usage (inside the backend image; reads the NLI reports, no model, no API)::

    docker run --rm -v "$PWD":/repo -w /repo -e PYTHONPATH=/repo/eval \\
        --entrypoint python ai-requirements-conflict-dectector-backend \\
        eval/budget_sim.py --markdown eval/reports/nli_budget_sim.md --json eval/reports/nli_budget_sim.json
"""

import argparse
import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pair_prompt_eval as pe
import run_benchmark as rb
from recall_by_layer import rule_hits

REPORTS = rb.ROOT / "eval" / "reports"
BUDGETS = (0.25, 0.50, 0.75, 1.00)
CATEGORIES = ("Conflicting", "Duplicate", "Dependent")
RANDOM_SEEDS = 50
RRF_K = 60  # the usual reciprocal-rank-fusion constant; not tuned
Key = tuple[str, str, str]  # style, a, b


def recorded_verdicts() -> list[dict[str, Any]]:
    """Every candidate with the recorded group-v3 verdict (replay; the app's settings)."""
    args = argparse.Namespace(
        llm=f"replay:{REPORTS / 'group_v3_pack.json'}", record=None, version="v2",
        group_version="v3", candidates="hybrid-adr35", dependent_gate=True, split="all",
        threshold=0.60, group_size=10, wait=0.0, attempts=1, adjudicated=None,
    )  # fmt: skip
    result = pe.run_groups(args)
    if result["failed_items"]:
        raise SystemExit(
            f"{result['failed_items']} items had no recorded reply — wrong settings?"
        )
    wrong = {
        (r["style"], *r["pair"].split("/")): r["predicted"] for r in result["errors"]
    }
    items = pe.candidate_items(0.60, rb.candidate_signals("hybrid-adr35"))
    for item in items:
        key = (item["style"], item["a"], item["b"])
        item["predicted"] = wrong.get(
            key, item["truth"]
        )  # not an error → the recorded verdict was right
    return items


def nli_scores(report: str) -> dict[Key, dict[str, float]]:
    rows = json.loads((REPORTS / f"{report}.json").read_text(encoding="utf-8"))["rows"]
    return {(r["style"], r["a"], r["b"]): r for r in rows}


class World:
    """Labels and rule hits for both analyses, computed once."""

    def __init__(self) -> None:
        self.labels: dict[Key, Any] = {}
        self.rules: set[Key] = set()
        self.every: list[Key] = []
        for style in pe.STYLES:
            data = pe._style_corpus(style)
            ids, subjects = list(data.text), set(data.subjects)
            pairs = [
                rb.key(a, b) for i, a in enumerate(ids) for b in ids[i + 1 :]
                if style == "document" or a in subjects or b in subjects
            ]  # fmt: skip
            self.every += [(style, a, b) for a, b in pairs]
            self.rules |= {(style, a, b) for a, b in rule_hits(data.text, pairs)}
            self.labels |= {
                (style, *rb.key(lb.r1, lb.r2)): lb for lb in data.labels if lb.r2
            }

    def findings(self, sent: dict[Key, str]) -> list[dict[str, str]]:
        """What a reviewer sees (``pair_prompt_eval.end_to_end``, with the rule hits cached)."""
        out = []
        for key in self.every:
            label = self.labels.get(key)
            if key not in sent and label is None and key not in self.rules:
                continue
            ai = sent.get(key, "None")
            predicted = (
                ai if ai != "None" else ("Conflicting" if key in self.rules else "None")
            )
            out.append({"split": label.split if label else pe.unlabelled_split(key[1], key[2]),
                        "truth": label.category if label else "None", "predicted": predicted})  # fmt: skip
        return out


def score(rows: list[dict[str, str]], split: str) -> dict[str, dict[str, float]]:
    chosen = [r for r in rows if r["split"] == split]
    result = {}
    for category in CATEGORIES:
        tp = sum(r["predicted"] == category == r["truth"] for r in chosen)
        fp = sum(r["predicted"] == category != r["truth"] for r in chosen)
        fn = sum(r["truth"] == category != r["predicted"] for r in chosen)
        result[category] = {"tp": tp, "fp": fp, "fn": fn,
                            "precision": tp / (tp + fp) if tp + fp else 0.0,
                            "recall": tp / (tp + fn) if tp + fn else 0.0}  # fmt: skip
    return result


def first_conflict(
    items: list[dict[str, Any]], order: Callable[[dict[str, Any]], float]
) -> dict[str, int]:
    """Position (1-based) of the first labelled conflict in each analysis's order."""
    out = {}
    for style in pe.STYLES:
        ranked = sorted(
            (i for i in items if i["style"] == style), key=lambda i: -order(i)
        )
        out[style] = next(
            n for n, i in enumerate(ranked, 1) if i["truth"] == "Conflicting"
        )
    return out


def simulate(
    items: list[dict[str, Any]],
    world: World,
    order: Callable[[dict[str, Any]], float],
    budget: float,
) -> tuple[dict[str, Any], int, int]:
    sent_items: list[dict[str, Any]] = []
    for style in pe.STYLES:
        mine = sorted(
            (i for i in items if i["style"] == style), key=lambda i: -order(i)
        )
        sent_items += mine[: round(len(mine) * budget)]
    sent = {(i["style"], i["a"], i["b"]): i["predicted"] for i in sent_items}
    rows = world.findings(sent)
    calls = len(pe.groups_by_style(sent_items, 10))
    return (
        {split: score(rows, split) for split in ("dev", "heldout")},
        len(sent_items),
        calls,
    )


def fusion(
    items: list[dict[str, Any]], signals: tuple[str, ...]
) -> Callable[[dict[str, Any]], float]:
    """Reciprocal-rank fusion of ``signals`` within each analysis (``app.embeddings.nli``)."""
    fused: dict[Key, float] = {}
    for style in pe.STYLES:
        mine = [i for i in items if i["style"] == style]
        for signal in signals:
            for rank, i in enumerate(sorted(mine, key=lambda i: -i[signal]), 1):
                key = (i["style"], i["a"], i["b"])
                fused[key] = fused.get(key, 0.0) + 1 / (RRF_K + rank)
    return lambda i: fused[(i["style"], i["a"], i["b"])]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--markdown", type=Path, default=None)
    args = parser.parse_args()

    items = recorded_verdicts()
    v2, zero = nli_scores("nli_finetuned_v2_e1"), nli_scores("nli_zero_shot")
    for item in items:
        key = (item["style"], item["a"], item["b"])
        if key not in v2 or key not in zero:
            raise SystemExit(
                f"no NLI score for {key}: run nli_eval.py with --pairs all first"
            )
        item["nli_v2"] = v2[key]["contradiction"]
        item["nli_zero"] = zero[key]["contradiction"]
        item["dup_zero"] = zero[key]["mutual_entailment"]
        item["dup_v2"] = v2[key]["mutual_entailment"]
    world = World()

    orders: dict[str, Callable[[dict[str, Any]], float]] = {
        "similarity": lambda i: i["similarity"],
        "v2 contradiction": lambda i: i["nli_v2"],
        "zero-shot contradiction": lambda i: i["nli_zero"],
        "v2 conflict or zero-shot duplicate": lambda i: max(i["nli_v2"], i["dup_zero"]),
    }
    # Reciprocal-rank fusion: one order serving each category's best signal — v2 for conflicts,
    # zero-shot mutual entailment for duplicates, similarity for dependencies (a Dependent verdict
    # only stands above the similarity threshold, ADR-35, so similar pairs are where they are).
    orders["fusion: v2 + zero-shot duplicate + similarity"] = fusion(
        items, ("nli_v2", "dup_zero", "similarity")
    )
    # ADR-38, the order the app uses: one model only (v2's own mutual entailment for duplicates).
    orders["fusion: v2 + v2 duplicate + similarity (app, ADR-38)"] = fusion(
        items, ("nli_v2", "dup_v2", "similarity")
    )
    results: list[dict[str, Any]] = []
    for name, order in orders.items():
        for budget in BUDGETS:
            scores, sent, calls = simulate(items, world, order, budget)
            results.append(
                {
                    "order": name,
                    "budget": budget,
                    "pairs": sent,
                    "calls": calls,
                    "scores": scores,
                }
            )
    for budget in BUDGETS:  # random: mean over shuffles
        runs = []
        for seed in range(RANDOM_SEEDS):
            rng = random.Random(seed)
            noise = {(i["style"], i["a"], i["b"]): rng.random() for i in items}
            runs.append(
                simulate(
                    items,
                    world,
                    lambda i, noise=noise: noise[(i["style"], i["a"], i["b"])],
                    budget,
                )
            )
        mean = {split: {c: {k: sum(r[0][split][c][k] for r in runs) / len(runs)
                            for k in ("tp", "fp", "fn", "precision", "recall")} for c in CATEGORIES}
                for split in ("dev", "heldout")}  # fmt: skip
        results.append({"order": f"random (mean of {RANDOM_SEEDS})", "budget": budget, "pairs": runs[0][1],
                        "calls": round(sum(r[2] for r in runs) / len(runs)), "scores": mean})  # fmt: skip
    firsts = {name: first_conflict(items, order) for name, order in orders.items()}

    lines = [
        "# Budget simulation — candidate order under a classification budget",
        "",
        (
            f"{len(items)} hybrid candidates (document "
            f"{sum(i['style'] == 'document' for i in items)}, "
            f"posts {sum(i['style'] == 'post' for i in items)}); "
            "verdicts replayed from group_v3_pack.json; "
            "rule checks always on; strict labels, end to end. "
            "tp/fn counts per split."
        ),
        "",
    ]
    for split in ("dev", "heldout"):
        lines += [f"## {split}", "",
                  "| order | budget | pairs | calls | Conflicting found (P) | Duplicate found (P) | Dependent found (P) |",
                  "|---|---|---|---|---|---|---|"]  # fmt: skip
        for r in results:
            cells = []
            for c in CATEGORIES:
                s = r["scores"][split][c]
                cells.append(f"{s['tp']:.1f}/{s['tp'] + s['fn']:.0f} ({s['precision']:.2f})"
                             if "random" in r["order"] else
                             f"{s['tp']}/{s['tp'] + s['fn']} ({s['precision']:.2f})")  # fmt: skip
            lines.append(
                f"| {r['order']} | {int(r['budget'] * 100)}% | {r['pairs']} | {r['calls']} | "
                + " | ".join(cells)
                + " |"
            )
        lines.append("")
    lines += ["## First labelled conflict in each order (position among the analysis's candidates)", "",
              "| order | document | posts |", "|---|---|---|"]  # fmt: skip
    lines += [
        f"| {name} | {f['document']} | {f['post']} |" for name, f in firsts.items()
    ]
    markdown = "\n".join(lines)
    print(markdown)
    if args.markdown:
        args.markdown.write_text(markdown + "\n", encoding="utf-8")
    if args.json:
        args.json.write_text(
            json.dumps({"results": results, "first_conflict": firsts}, indent=1),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
