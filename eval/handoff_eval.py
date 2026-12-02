"""Hand-off signal for Dependent pairs, measured on benchmark v2 with no LLM call (US-05, NFR-21,
NFR-37; ADR-35; ``app.embeddings.handoff``; ``eval/reports/nli_cross_encoder.md`` §6).

1. **Retrieval** — on every pair of both analyses (the planted SRS; each post against the SRS
   and the other posts): which labelled dependencies the hand-off fires on, with the right
   direction (labels read "r1 depends on r2": r1 is the consumer), and how many pairs it adds
   beyond the hybrid candidates (ADR-35).
2. **As a predictor** — of the pairs it fires on, how many are labelled Dependent (strict).
3. **As a gate exception** — the recorded group-v3 verdicts are replayed *without* the Dependent
   gate, then three policies are applied and scored end to end (rule checks on):
   no gate; today's gate (a Dependent verdict stands only at similarity ≥ 0.60);
   gate + hand-off (it also stands when the hand-off fires on the pair, either direction).
   New candidates the hand-off would add have no recorded verdict; they need a live run.
4. **The directed check** (``--verify live|replay:<file>``) — the app's hand-off check
   (``Classifier.verify_handoff``, prompt ``handoff_v1``) on every pair where the hand-off fires
   and the verdict after today's gate is None or the pair was never a candidate, as the worker
   asks it; scored as the policy "gate + verified hand-off". ``--record`` keeps the replies.

    LLM_PROVIDER=groq python eval/handoff_eval.py --verify live --record eval/reports/handoff_v1_pack.json
    python eval/handoff_eval.py --verify replay:eval/reports/handoff_v1_pack.json

Usage (inside the backend image)::

    docker run --rm -v "$PWD":/repo -w /repo -e PYTHONPATH=/repo/eval \\
        --entrypoint python ai-requirements-conflict-dectector-backend \\
        eval/handoff_eval.py --markdown eval/reports/handoff.md --json eval/reports/handoff.json
"""

import argparse
import json
from pathlib import Path
from typing import Any

import pair_prompt_eval as pe
import run_benchmark as rb
from budget_sim import REPORTS, World, score
from single_prompt_eval import make_llm

from app.classification.classifier import Classifier, handoff_dependency
from app.classification.llm_client import LLMError
from app.classification.schemas import RequirementInput
from app.embeddings.handoff import HANDOFF_VERSION, handoffs

THRESHOLD = 0.60
Key = tuple[str, str, str]


def fired() -> dict[Key, list[tuple[str, str, str]]]:
    """Sorted pair → [(consumer, producer, what)] for every hand-off in both analyses."""
    out: dict[Key, list[tuple[str, str, str]]] = {}
    for style in pe.STYLES:
        data = pe._style_corpus(style)
        sources = set(data.subjects) if style == "post" else None
        for h in handoffs(data.text, sources):
            out.setdefault((style, *rb.key(h.consumer, h.producer)), []).append(
                (h.consumer, h.producer, h.what)
            )
    return out


def verify(
    hits: dict[Key, list[tuple[str, str, str]]], todo: list[Key], spec: str, record: Path | None
) -> dict[Key, tuple[str, str]]:
    """Ask the hand-off check on each pair of ``todo`` (each direction the signal found, until
    one is confirmed); return the confirmed pairs with (consumer, producer)."""
    llm, recorder = make_llm(spec, record)
    brief = json.loads((rb.BENCHMARK / "brief.json").read_text(encoding="utf-8"))
    texts = {style: pe._style_corpus(style).text for style in pe.STYLES}
    classifier = Classifier(llm)
    confirmed: dict[Key, tuple[str, str]] = {}
    for number, key in enumerate(todo, 1):
        for consumer, producer, what in hits[key]:
            a, b = texts[key[0]][consumer], texts[key[0]][producer]
            try:
                verdict = classifier.verify_handoff(
                    RequirementInput(id=consumer, text=a), RequirementInput(id=producer, text=b),
                    what, pack=rb.render_pack(brief, "\n".join((a, b))),
                )  # fmt: skip
            except LLMError as error:
                print(f"check {number}/{len(todo)} {consumer}->{producer}: {type(error).__name__}")
                continue
            if handoff_dependency(verdict, consumer_is_a=True) is not None:
                confirmed[key] = (consumer, producer)
                break
        if recorder is not None and record is not None:
            record.write_text(json.dumps(recorder.replies, indent=1), encoding="utf-8")
    print(f"hand-off checks: {llm.calls} calls, {len(confirmed)} of {len(todo)} pairs confirmed")
    return confirmed


def raw_verdicts() -> list[dict[str, Any]]:
    """Every hybrid candidate with its recorded verdict, before the Dependent gate."""
    args = argparse.Namespace(
        llm=f"replay:{REPORTS / 'group_v3_pack.json'}", record=None, version="v2",
        group_version="v3", candidates="hybrid-adr35", dependent_gate=False, split="all",
        threshold=THRESHOLD, group_size=10, wait=0.0, attempts=1, adjudicated=None,
    )  # fmt: skip
    result = pe.run_groups(args)
    if result["failed_items"]:
        raise SystemExit(f"{result['failed_items']} items had no recorded reply")
    wrong = {(r["style"], *r["pair"].split("/")): r["predicted"] for r in result["errors"]}
    items = pe.candidate_items(THRESHOLD, rb.candidate_signals("hybrid-adr35"))
    for item in items:
        item["raw"] = wrong.get((item["style"], item["a"], item["b"]), item["truth"])
    return items


def policy_of(item: dict[str, Any], name: str) -> str:
    """A candidate's verdict under a Dependent gate policy (see the module docstring)."""
    raw = str(item["raw"])
    if name in ("hand-off as finding", "gate + verified hand-off"):
        name = "today's gate"
    if raw != "Dependent" or name == "no gate" or item["similarity"] >= THRESHOLD:
        return raw
    if name == "gate + hand-off" and item.get("handoff"):
        return raw
    return "None"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", type=Path, default=None)
    parser.add_argument("--markdown", type=Path, default=None)
    parser.add_argument("--verify", default=None, help="live | replay:<file> | resume:<file>")
    parser.add_argument("--record", type=Path, default=None, help="save the check replies")
    args = parser.parse_args()

    world = World()
    hits = fired()
    items = raw_verdicts()
    candidates = {(i["style"], i["a"], i["b"]) for i in items}
    for item in items:
        item["handoff"] = (item["style"], item["a"], item["b"]) in hits
    dependents = {k: lb for k, lb in world.labels.items() if lb.category == "Dependent"}

    confirmed: dict[Key, tuple[str, str]] = {}
    if args.verify:
        gated = {(i["style"], i["a"], i["b"]): policy_of(i, "today's gate") for i in items}
        todo = sorted(k for k in hits if gated.get(k, "None") == "None")
        confirmed = verify(hits, todo, args.verify, args.record)

    calls = "no LLM call" if not args.verify else f"hand-off checks: {args.verify.split(':')[0]}"
    lines = [f"# Hand-off signal ({HANDOFF_VERSION}) — benchmark v2, {calls}", ""]
    # 1. retrieval
    lines += ["## 1. Labelled dependencies", "",
              "| pair (r1 depends on r2) | split | hand-off fires | direction right | evidence | hybrid candidate |",
              "|---|---|---|---|---|---|"]  # fmt: skip
    per_label = []
    for key, lb in sorted(dependents.items(), key=lambda kv: (kv[1].split, kv[0])):
        found = hits.get(key, [])
        right = any(c == lb.r1 and p == lb.r2 for c, p, _ in found)
        evidence = "; ".join(sorted({w for _, _, w in found})) or "—"
        per_label.append({"pair": f"{lb.r1}/{lb.r2}", "split": lb.split, "fires": bool(found),
                          "direction_right": right, "candidate": key in candidates})  # fmt: skip
        lines.append(f"| {lb.r1} → {lb.r2} | {lb.split} | {'yes' if found else 'no'} | "
                     f"{'yes' if right else '—'} | {evidence} | {'yes' if key in candidates else 'no'} |")  # fmt: skip
    # 2. as a predictor
    by_truth: dict[str, int] = {}
    for key in hits:
        lb = world.labels.get(key)
        truth = lb.category if lb else "unlabelled"
        by_truth[truth] = by_truth.get(truth, 0) + 1
    outside = [k for k in hits if k not in candidates]
    lines += ["", "## 2. Where it fires", "",
              f"{len(hits)} pairs ({len(outside)} outside the hybrid candidates). By label: "
              + ", ".join(f"{t} {n}" for t, n in sorted(by_truth.items())) + ".", "",
              "Pairs outside the candidates it would add: "
              + (", ".join(f"{k[1]}/{k[2]} ({world.labels[k].category if k in world.labels else 'unlabelled'})"
                           for k in sorted(outside)) or "none") + "."]  # fmt: skip
    results = {}
    lines += ["", "## 3. Dependent verdicts under each policy (recorded verdicts, end to end, strict)", "",
              "`hand-off as finding`: today's gate, plus a Dependent finding wherever the hand-off fires and "
              "the AI said None or never saw the pair — an upper bound for a verifier that confirms every "
              "hand-off; it overrides no Conflicting or Duplicate verdict.", "",
              "| policy | split | Dependent found | false Dependent | precision | recall |", "|---|---|---|---|---|---|"]  # fmt: skip
    names = ["no gate", "today's gate", "gate + hand-off", "hand-off as finding"]
    if args.verify:
        names.append("gate + verified hand-off")
    for name in names:
        sent = {(i["style"], i["a"], i["b"]): policy_of(i, name) for i in items}
        extra = hits if name == "hand-off as finding" else confirmed if "verified" in name else {}
        sent = {k: v if v != "None" or k not in extra else "Dependent" for k, v in sent.items()}
        sent |= {k: "Dependent" for k in extra if k not in sent}
        rows = world.findings(sent)
        for split in ("dev", "heldout"):
            s = score(rows, split)["Dependent"]
            results[(name, split)] = s
            lines.append(f"| {name} | {split} | {s['tp']}/{s['tp'] + s['fn']} | {s['fp']} | "
                         f"{s['precision']:.2f} | {s['recall']:.2f} |")  # fmt: skip
    # what the AI said on each labelled dependency (before any gate)
    raw_of = {(i["style"], i["a"], i["b"]): i for i in items}
    lines += ["", "## 4. The AI's verdict on each labelled dependency (before the gate)", "",
              "| pair | split | AI said | similarity | hand-off fires |", "|---|---|---|---|---|"]  # fmt: skip
    for key, lb in sorted(dependents.items(), key=lambda kv: (kv[1].split, kv[0])):
        item = raw_of.get(key)
        said = item["raw"] if item else "not a candidate"
        similarity = f"{item['similarity']:.2f}" if item else "—"
        lines.append(f"| {lb.r1}/{lb.r2} | {lb.split} | {said} | {similarity} | {'yes' if key in hits else 'no'} |")
    markdown = "\n".join(lines)
    print(markdown)
    if args.markdown:
        args.markdown.write_text(markdown + "\n", encoding="utf-8")
    if args.json:
        payload = {"labelled": per_label, "fired": {"/".join(k): v for k, v in hits.items()},
                   "gate": {f"{n}|{s}": v for (n, s), v in results.items()}}  # fmt: skip
        args.json.write_text(json.dumps(payload, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
