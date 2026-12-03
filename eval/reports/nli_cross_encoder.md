# NLI cross-encoder — zero-shot, fine-tuned v1 and v2 (exploratory)

| | |
|---|---|
| **Question** | Does an NLI cross-encoder (both requirements read together) help find Conflicting and Duplicate pairs better than the similarity we already have? Open decision "Advanced ML/DL depth" (`decision-log.md`) |
| **Requirements** | US-05 (recall first), NFR-21, NFR-37, DR-10 (similarity ≠ conflict), ADR-30 §2 (no signal vetoes a pair), ADR-35 |
| **Base model** | `cross-encoder/nli-deberta-v3-base` (MNLI/SNLI-trained DeBERTa-v3, 3 labels: contradiction / entailment / neutral) |
| **Benchmark** | benchmark v2: planted SRS + 40 posts, 4,950 pairs, 25 labelled conflicts (15 dev, 10 held-out), 18 duplicates, 13 dependencies |
| **Status** | §7.1 is built as ADR-38 (Proposed): the fine-tuned v2 model orders a run's pending pairs (`app/embeddings/nli.py`), off unless `NLI_MODEL` is set. The pre-check note in the prompt (§7.1, second half) is not built |
| **Date** | 22–23 Nov 2026 |

## 1. Summary

* **Off the shelf, NLI is no use for conflicts.** It calls almost every pair of requirements about the same
  subject a contradiction: 224 flags on the 372 candidates for 24 real conflicts (11% precision), and 1,195 pairs
  *outside* the candidates above 0.95 with no conflict among them.
* **Fine-tuned on our own pairs (v2), it ranks conflicts far better than similarity**: held-out average precision
  0.81 against 0.38 for similarity, with 9 of 10 held-out conflicts above 0.5 among 21 flags (43% precision).
* **It is not a dependency detector.** No NLI score separates Dependent pairs (average precision 0.04–0.09, the
  base rate). See §6.
* **Recommended use:** a ranking signal inside the candidate caps and a "pre-check note" in the pair prompt —
  never a filter that drops pairs (ADR-30). The pairs it still misses are the shapes the rule checks (S3 quantity
  clash, S5 bounded vs unbounded) already cover.

## 2. How it was measured

`eval/nli_eval.py` scores every pair of benchmark v2 in both orders and reports:

* **Conflicting score** — the mean of P(contradiction | A, B) and P(contradiction | B, A).
* **Duplicate score** — min(P(entailment | A→B), P(entailment | B→A)): a duplicate entails both ways.
* **AUC and average precision (AP)** against strict labels, next to MiniLM cosine similarity on the same pairs.
  Unlabelled pairs count as negatives; they go to dev or held-out by the hash `pair_prompt_eval` uses.
* **Model choice on dev only.** Held-out was read for the zero-shot and v1 runs (no choice depended on them) and
  read once more for the chosen v2 model, after it was chosen on dev.

Strict labels and a small set: one conflict moves a dev number by about 7 points, a held-out one by 10.

## 3. Training data (`eval/nli/`)

No benchmark sentence is in the training data: a pair is dropped if either side shares a six-word sequence with a
benchmark v2 requirement, post or reworded pair (12–14 pairs dropped). Splits are by source sentence.

| | v1 | v2 |
|---|---|---|
| Hand-written pairs (`handwritten_pairs*.jsonl`, other domains: orders, clinics, logistics, IoT…) | 169 | 287 |
| Rule-made pairs from `FR_NFR_Dataset.xlsx` (~6,000 requirements, many projects; local, git-ignored) | 3,701 | 5,050 |
| Training rows (both orders; hand-written ×3) | 7,666 | 10,778 + 8,000 MNLI |
| Contradiction / neutral / entailment | 27 / 51 / 22 % | 33 / 45 / 22 % |
| Training (Colab T4) | 3 epochs, lr 2e-5, ~90 s/epoch | 2 epochs, lr 1e-5, ~225 s/epoch |

Rule families (`build_pairs.py`): a number changed or a *shall* negated for the same subject (contradiction); the
same edits under *different* scopes or actors (neutral — the REQ-004/REQ-020 shape); synonym swaps and reshaped
sentences ("It is required that…") (entailment both ways); a sentence against a narrower scoped copy (entailment
one way); different sentences from the same project (neutral). v2 added reworded contradictions, reworded
duplicates and actor swaps, for the reason in §4.

## 4. What v1 got wrong, and why v2 exists

v1 learned a shortcut. Every rule-made contradiction was the *same sentence with one edit*, and every pair of
*different* sentences was neutral, so it learned "same wording → conflict, different wording → neutral". It scored
10 of 25 labelled conflicts near 0, including REQ-021/REQ-023 and every meaning-level conflict
(REQ-024/REQ-028 hashed vs plaintext, REQ-002/REQ-012, REQ-038/REQ-039), and forgot how to recognise reworded
duplicates (held-out duplicate AUC 0.995 → 0.74). Its synthetic validation score was 0.997 — the synthetic score
says nothing about the benchmark.

v2 adds contradictions that are worded differently, near-identical pairs that do not conflict, 118 more
hand-written pairs, and 8,000 general MNLI pairs so it keeps its general reading (MNLI accuracy 0.907 before and
after).

## 5. Results

**Conflicting, on the 372 hybrid candidates** (the pairs the LLM sees today):

| | Zero-shot | v1 | **v2, epoch 1 (chosen)** | v2, epoch 2 | Similarity |
|---|---|---|---|---|---|
| Dev AUC / AP | 0.78 / 0.20 | 0.92 / 0.58 | **0.91 / 0.61** | 0.92 / 0.53 | 0.69 / 0.16 |
| Dev: P > 0.5 flags / conflicts found (of 15) | 120 / 14 | 12 / 8 | **28 / 12** | 26 / 12 | — |
| Held-out AUC / AP | 0.79 / 0.16 | 0.96 / 0.79 | **0.97 / 0.81** | not read | 0.85 / 0.38 |
| Held-out: P > 0.5 flags / conflicts found (of 10) | 104 / 10 | 10 / 7 | **21 / 9** | not read | — |
| Pairs outside the candidates with P > 0.5 (none a conflict) | 2,298 | 10 | 84 | 49 | — |

Epoch 1 was chosen over epoch 2 on dev: same conflicts found, better AP, and better duplicates.

**Duplicate**, on the candidates: v2 epoch 1 dev AUC / AP 0.93 / 0.81, held-out 0.94 / 0.63. The *zero-shot*
model is still the best duplicate detector (held-out AUC 0.995, AP 0.80); fine-tuning cost some of it.

**Ranking.** Sending candidates in v2 order reaches every labelled conflict after 83 of 189 document pairs and 57
of 183 post pairs; in similarity order, after 165 and 166.

**Still missed by v2** (score < 0.5):

| Pair | Split | Score | Shape | Covered elsewhere |
|---|---|---|---|---|
| REQ-021/REQ-023 | dev | 0.13 | "time out after 2 s" vs "permitted up to 10 s before timeout" | S3 quantity clash (rule check) |
| REQ-036/REQ-037 | dev | 0.07 | "at most 3 concurrent sessions" vs "any number of devices at the same time" | S5 bounded vs unbounded |
| P-08/REQ-027 | dev | 0.00 | | no |
| REQ-034/REQ-035 | held-out | 0.29 | "retained for seven years" vs "older than 12 months deleted" | S3, partly |

## 6. Dependent

NLI has no "depends on" label, and no score built from its three probabilities separates the 13 labelled
dependencies (candidates; AP base rate is 0.04 on dev):

| | Dev AUC / AP | Held-out AUC / AP |
|---|---|---|
| v2: max one-way entailment | 0.63 / 0.07 | 0.65 / 0.05 |
| v2: mean neutral | 0.56 / 0.06 | 0.65 / 0.04 |
| Similarity | 0.67 / 0.08 | 0.79 / 0.09 |

v2 scores 12 of the 13 dependencies as plainly neutral (contradiction ≈ 0, entailment ≈ 0). That is correct for
NLI — "store a verified e-mail address" neither entails nor contradicts "e-mail a confirmation after sign-up" —
and it is useful in one way: a high-neutral, low-contradiction score on a pair the LLM calls Conflicting is a
reason for a second look. It gives no positive signal for Dependent.

What would address Dependent (the weakest category: P / R 0.50 / 0.50 on dev, `accuracy_hybrid.md` §6):

1. **A deterministic hand-off signal.** One requirement *produces* a value or state (store, record, define,
   configure, set, create) and the other *uses* the same thing (send to, based on, use, when … is, the configured
   …). The REQ-006/REQ-008 and REQ-013/REQ-017 shapes. It could also be the exception to `gate_dependent`, which
   now rejects any Dependent verdict below the similarity threshold.
2. **A directed verifier prompt** for proposed dependencies and for None verdicts on hand-off pairs: name what B
   provides and where A uses it; fail on a shared topic or a more specific version of the same rule.
   **Built (hand-off v1, `app/embeddings/handoff.py`, measured in `handoff.md`, no LLM call).** It fires on 30
   pairs in both analyses and on 11 of the 14 labelled dependencies, every time in the labelled direction (dev 9/10,
   held-out 2/4). It reaches REQ-008/REQ-027, the one dependency no candidate signal reached. As an exception to
   `gate_dependent` it changes nothing: the AI's misses are not gated, they are **None verdicts** — and every
   labelled dependency the AI called None (dev 5, held-out 1) is one the hand-off fires on. An upper bound, if a
   verifier confirmed every hand-off: dev Dependent recall 0.50 → 1.00 at the same strict precision (0.50);
   held-out recall 0.75 → 1.00 with precision 0.43 → 0.21 (most extra flags are unlabelled pairs of the same
   shape, e.g. a monthly report sent by e-mail uses the stored e-mail address). Caveat: the rules were written
   from the dev dependencies; the held-out texts were seen while reading the labels, so held-out is not a clean
   test of the rules.

   **Wired in (ADR-36)** as a candidate signal and a directed **hand-off check** (prompt `handoff_v1`) on pairs the
   classifier calls None. Live on Groq, 22 checks, 8 confirmed; end to end and strict, Dependent dev 5/10 → **9/10**
   found with precision 0.50 → **0.60**; held-out 3/4 → **4/4**, precision 0.43 → 0.40 (`handoff.md` §3).
3. **Later, a five-way cross-encoder** (conflict, duplicate, A depends on B, B depends on A, none). It needs
   dependency training pairs, which no dataset we have contains; they would have to be hand-written, as the
   conflict pairs were. Today's training data labels dependency-shaped pairs *neutral*, which a five-way model
   would have to relabel.

## 7. Recommendation

1. **Use v2 as a ranking signal, not a filter.** Order candidates by P(contradiction) inside the per-requirement
   and per-run caps (ADR-30 §2: a signal never vetoes), and add a pre-check note to the pair prompt
   ("NLI: contradiction 0.97"). Measure on dev whether the note changes LLM verdicts before relying on it.
2. **Keep the rule checks** — v2's misses are their shapes.
3. **Do not flag conflicts from the score alone.** Even at 0.85, about half of v2's flags on candidates are not
   labelled conflicts; DR-10 and ADR-06 apply to this score as to similarity.
4. **For Dependent, build the hand-off signal and the directed verifier first** (§6); NLI does not help there.
5. **Before trusting the numbers more,** adjudicate the pairs v2 flags that nobody labelled, and add a test set
   made of whole new documents (e.g. a few PURE SRS documents): ten requirement IDs appear in both dev and
   held-out labels, which is fine for prompts but not for a trained model.

Cost if adopted: ~740 MB model (370 MB in fp16), CPU inference of the 372 candidates in about a minute in the
worker; no LLM calls.

## 8. Budget simulation — does the order matter when not every candidate can be classified?

Today every candidate is classified (the ADR-30 caps are not built), so ordering alone changes no finding. It
matters when a budget binds — a free-tier quota running out mid-analysis, or a cap. `eval/budget_sim.py` replays the
recorded group-v3 verdicts (no LLM call), "sends" only the first part of each analysis's candidates in a given
order, keeps rule checks on for every pair, and scores what a reviewer would see (strict, end to end). At 100% it
reproduces `accuracy_hybrid.md` §6 exactly. Full tables: `nli_budget_sim.md`.

Conflicts found at **25% of the pairs** (93 pairs, 37–45 calls instead of ~81):

| Order | Dev conflicts | Held-out conflicts | Dev duplicates | Dev dependencies |
|---|---|---|---|---|
| Similarity (today's natural order) | 10 / 15 | 8 / 10 | 9 / 14 | 5 / 10 |
| Random (mean of 50) | 9.1 / 15 | 7.8 / 10 | 2.7 / 14 | 1.1 / 10 |
| **v2 P(contradiction)** | **15 / 15** | **10 / 10** | 4 / 14 | 1 / 10 |
| v2 conflict or zero-shot duplicate (max) | 15 / 15 | 10 / 10 | 7 / 14 | 1 / 10 |

At **50% of the pairs** (~57–61 calls), "v2 conflict or zero-shot duplicate" matches the full run on dev in all
three categories (15/15, 11/14, 5/10) and on held-out for conflicts and duplicates (10/10, 4/4), but finds none of
the 3 held-out dependencies the full run finds. A rank fusion that adds similarity recovers those (3/4) and loses
one held-out conflict (9/10). The first labelled conflict comes first in the v2 order in both analyses (4th and 2nd
by similarity).

Read with care: one pair moves these numbers; verdicts are reused from the groups they were recorded in, and
smaller budgets build different groups. And **calls do not shrink with pairs**: 25% of the pairs still costs about
half the calls, because the groups get smaller.

So: if a budget is introduced, order by **v2 conflict or zero-shot duplicate**; Dependent then relies on the
similarity-ordered tail (a Dependent verdict only stands above the similarity threshold anyway, ADR-35). Without a
budget, ordering is worth only the earlier first finding.

## 9. Reproduce

```bash
python eval/nli/build_pairs.py              # needs FR_NFR_Dataset.xlsx in the repository root
# train on Colab: see the docstring of eval/nli/train_colab.py (T4, ~8 minutes for v2)
docker run --rm -v "$PWD":/repo -w /repo -v "$HOME/.cache/huggingface":/home/app/.cache/huggingface \
    -e PYTHONPATH=/repo/eval --entrypoint python ai-requirements-conflict-dectector-backend \
    eval/nli_eval.py --pairs all --model eval/nli/model/nli-req-deberta-v2/epoch-1 \
    --json eval/reports/nli_finetuned_v2_e1.json --markdown eval/reports/nli_finetuned_v2_e1.md
python eval/nli_eval.py --scores eval/reports/nli_finetuned_v2_e1.json   # re-score, no model
docker run --rm -v "$PWD":/repo -w /repo -e PYTHONPATH=/repo/eval --entrypoint python \
    ai-requirements-conflict-dectector-backend eval/budget_sim.py \
    --markdown eval/reports/nli_budget_sim.md --json eval/reports/nli_budget_sim.json   # §8, no LLM call
```

Per-run reports: `nli_zero_shot`, `nli_finetuned_v1`, `nli_finetuned_v2_e1`, `nli_finetuned_v2_e2` (`.md` and `.json`).
