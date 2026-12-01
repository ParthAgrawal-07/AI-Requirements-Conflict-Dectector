# Accuracy push — hybrid candidates and guide-aligned prompts (ADR-35)

| | |
|---|---|
| **Requirements** | US-05 (accuracy, recall first), NFR-21 (accuracy per category), NFR-37 (recall by layer), DR-10 |
| **Goal** | Find every labelled issue ("cover all findings") and get each category as close to 95% precision and recall as the labels allow |
| **Model** | Groq `openai/gpt-oss-120b`, JSON mode, context pack on, one-vs-many groups of 10 (ADR-34) |
| **Embedder** | `all-MiniLM-L6-v2`, top-*k* 10, similarity threshold 0.60 (the app's defaults) |
| **Data** | benchmark v2: planted SRS (60 requirements, 55 labels) and 40 posts (56 labels); dev and held-out splits as labelled |
| **Date** | 15–22 Nov 2026 |

## 1. How it is measured

* **Strict labels are the headline.** A flag on a pair nobody labelled counts as a false positive. The labelling guide
  (§10) asks for such findings to be adjudicated and for precision to be reported strict and adjudicated, so
  `eval/benchmark_v2/adjudications_proposed.csv` proposes labels — but only the two that **follow mechanically from
  existing labels through a labelled Duplicate** (P-06/P-14 Conflicting, because P-14 duplicates REQ-048 and P-06
  conflicts with REQ-048; REQ-050 depends on REQ-041 as it does on REQ-040). Judgement calls are listed in §7 for the
  annotators and are not scored.
* **End to end.** Scores cover every labelled pair, as a reviewer sees the findings: a labelled pair that no candidate
  signal reached is a miss; a rule check (US-58) that fires on a pair the AI called None, or never saw, is a Conflicting
  finding because the app stores it as one.
* **Dev for tuning, held-out read once.** Pair runs classify every candidate of both splits in the app's own groups
  and record every reply, so the held-out split is re-scored from the recording without new calls — and read once,
  after the version is chosen. Unlabelled pairs go to dev or held-out by a hash, so both splits have negatives.
* **No benchmark sentence in a prompt.** A test checks that no four-word phrase of any benchmark requirement, post or
  reworded pair appears in the new prompts (§5).

## 2. Retrieval — the ceiling for everything else

`eval/run_benchmark.py --candidates hybrid-adr35 --threshold 0.60 --llm none` (free). Parameters were chosen on the dev
split; the same sweep also printed held-out numbers, and the setting chosen is the best on dev regardless.

| | Similarity ≥ 0.60 (before) | Hybrid (ADR-35) |
|---|---|---|
| Labelled issue pairs reaching the classifier — document | 17 / 20 | **19 / 20** |
| … posts | 28 / 37 | **37 / 37** |
| Candidate pairs (both styles) | 149 | 372 |
| One-vs-many calls | 50 | 83 |

Pairs only the new signals reach: REQ-002/REQ-012 and P-01/REQ-032 (nearest, opposed concepts), REQ-036/REQ-037 and
P-07/REQ-037 (nearest), P-10/REQ-003 (shared terms — "sign-in" folded to "login"), P-11/REQ-012 (opposed concepts),
P-13/REQ-024, P-15/REQ-040, P-15/REQ-041, P-17/REQ-046, P-19/REQ-027. The one pair still missed is REQ-008/REQ-027, a
dependency that shares only the word "email".

## 3. Pair classification

### Baseline: similarity 0.60, group prompt v1 (recorded run of 9 Nov, replayed)

| dev, end to end | Precision | Recall | F1 |
|---|---|---|---|
| Conflicting | 0.92 | 0.73 | 0.81 |
| Duplicate | 1.00 | 0.71 | 0.83 |
| Dependent | 0.60 | 0.30 | 0.40 |

### Group prompt v2 (pair sections v5) on hybrid candidates

v5 rewrote all three sections around the labelling guide's coverage test, with examples from an orders-and-payments
domain, and added a decision order (conflict → coverage → dependency → None) to the system prompt.

**Same 87 dev pairs, v1 against v2** (TP / FP / FN):

| | v1 | v2 |
|---|---|---|
| Conflicting | 10 / 1 / 0 | 9 / 1 / 1 |
| Duplicate | 10 / 0 / 3 | 11 / 0 / 2 |
| Dependent | 3 / 2 / 3 | 5 / 9 / 1 |

v2 fixed REQ-005/REQ-019 (the guide's own Duplicate example), REQ-040/REQ-050 and P-18/REQ-034 (presuppositions),
and REQ-041/REQ-050 (adjudicated). It lost P-04/REQ-026 (100 MB vs 25 MB upload limits) to its new bullet that "a
stricter rule for part of the subject is not a conflict". Its Dependent definition is broader: six new false
Dependents on these pairs.

**End to end, dev** (the 120 pairs only the new signals add are included):

| | P | R | F1 | adjudicated P / R |
|---|---|---|---|---|
| Conflicting | 0.78 | **0.93** | 0.85 | same |
| Duplicate | 1.00 | **0.86** | 0.92 | same |
| Dependent | 0.29 | **0.60** | 0.39 | 0.33 / 0.64 |

Recall rose in every category; Dependent precision fell. Of its 15 false positives, 4 are clear errors (REQ-009/REQ-016
and P-36/REQ-044 are labelled None; P-22/REQ-052, P-35/REQ-039), 3 say that logging or locking sign-ins depends on
REQ-001 (authentication), and 8 are dependencies the guide's own definition supports but nobody labelled (§7).

### Group prompt v3 (pair sections v6) and the Dependent gate — adopted

v6 keeps v1's Conflicting rules with examples from the orders domain (§5), keeps v5's Duplicate section, and allows
Dependent in three forms only (uses a value, acts on a state a specific rule creates, extends a message or report the
other introduces) — never on a basic capability the whole system assumes, never on a more specific case.

Dependent verdicts on pairs only the new signals reach were 0 right in 7 (v3) and 1 in 7 (v2) on dev, while every dev
dependency the model found has similarity ≥ 0.70. So a Dependent verdict now stands only when the pair's similarity
reaches the project's threshold (`gate_dependent`, applied where findings are stored); conflicts and duplicates are
kept at any similarity — that is what the new signals are for (7 dev conflicts found below 0.70).

| dev, end to end | Baseline (sim + v1) | v2 | **v3 + gate** | v3 + gate, adjudicated |
|---|---|---|---|---|
| Conflicting P / R | 0.92 / 0.73 | 0.78 / 0.93 | **0.79 / 1.00** | same |
| Duplicate P / R | 1.00 / 0.71 | 1.00 / 0.86 | **1.00 / 0.79** | same |
| Dependent P / R | 0.60 / 0.30 | 0.29 / 0.60 | **0.50 / 0.50** | 0.60 / 0.55 |
| Macro F1 | 0.683 | 0.719 | **0.754** | 0.778 |

**Same pairs, v1 against v3 + gate** — what the prompt change alone does (TP / FP / FN):

| | dev (87 pairs): v1 | v3 + gate | held-out (62 pairs): v1 | v3 + gate |
|---|---|---|---|---|
| Conflicting | 10 / 1 / 0 | 10 / 1 / 0 | 9 / 1 / 0 | 9 / 2 / 0 |
| Duplicate | 10 / 0 / 3 | 10 / 0 / 3 | 4 / 0 / 0 | 4 / 0 / 0 |
| Dependent | 3 / 2 / 3 | 5 / 5 / 1 | 3 / 3 / 0 | 3 / 4 / 0 |

On the same pairs the new prompt is level with v1 for Conflicting and Duplicate and trades Dependent precision for
recall. **The recall gain comes from retrieval**: the pairs only the hybrid signals reach add 5 conflicts on dev and 1
on held-out. Run-to-run variance is about one pair per category: the Duplicate section is identical in v2 and v3, yet
P-09/P-32 was found in one run and not the other.

## 4. Single-requirement checks — v3 kept, v4 measured and not adopted

v4 added two bullets: a qualifier naming a checkable state ("confirmed order") is not vague; choosing *one* item of a
well-known kind is design, not a missing fact. Dev, Groq, every item answered (`single_v4_pack.json`):

| dev | v3 P / R | v4 P / R |
|---|---|---|
| Ambiguous | 0.91 / 1.00 | 1.00 / 1.00 |
| Incomplete | 0.82 / 1.00 | 0.88 / **0.78** |

v4 removed two false positives but lost two real Incomplete findings (REQ-057, a policy referenced but never defined;
REQ-030). Recall comes first, so **single checks stay on v3**; v4 stays in the code, switched off. Held-out was not
read for v4.

## 5. Leakage in the original Conflicting section

The leakage test written for v5 also caught `conflict_v1.txt`, in production since Sprint 2: its examples are benchmark
sentences — "API requests time out after 2 seconds" vs "… up to 10 seconds" is REQ-021/REQ-023, "all user data
encrypted at rest" vs "administrators recover credentials in plaintext" mirrors REQ-002/REQ-024, and admin vs guest
session expiry is REQ-004/REQ-020. Earlier Conflicting scores were partly measured on the prompt's own examples.
`conflict_v3.txt` keeps the rules and replaces the examples; `test_v5_examples_do_not_come_from_the_benchmark` now
checks v5 and v6 against every SRS requirement, post and reworded pair.

## 6. Result — the system as now configured

Hybrid candidates (ADR-35), group prompt v3 with the Dependent gate, single prompt v3, rule checks. Strict labels, end
to end; held-out read once, after every choice above was made on dev.

| | dev P / R / F1 | held-out P / R / F1 |
|---|---|---|
| Conflicting | 0.79 / **1.00** / 0.88 | 0.71 / **1.00** / 0.83 |
| Duplicate | 1.00 / 0.79 / 0.88 | 1.00 / **1.00** / 1.00 |
| Dependent | 0.50 / 0.50 / 0.50 | 0.43 / 0.75 / 0.55 |
| Ambiguous | 0.91 / **1.00** / 0.95 | 0.80 / **1.00** / 0.89 |
| Incomplete | 0.82 / **1.00** / 0.90 | 0.33 / **1.00** / 0.50 |

| All five categories, both splits (micro) | Before (similarity, group v1) | Now |
|---|---|---|
| Labelled issues found (recall) | 65 / 82 = **0.79** | 73 / 82 = **0.89** |
| Precision, strict | 0.81 | 0.75 |
| Decisions right, pairs (every labelled or flagged pair) | — | 0.92 dev · 0.95 held-out |
| Decisions right, single requirements | 0.95 dev · 0.89 held-out | same (v3) |

**Against the 95% goal, plainly:** recall is 100% for Conflicting, Ambiguous and Incomplete on both splits and for
Duplicate on held-out, and about 92–95% of all pair and single decisions are right. Per-category **precision is not
at 95%**, and Dependent is near 50%. Two reasons, both visible in the errors:

1. **The labels do not cover what the wider net now finds.** The annotators labelled pairs the old 0.75 filter showed
   them. Of the held-out Conflicting "false positives", REQ-002/REQ-024 and P-11/REQ-024 (all user data encrypted at
   rest vs administrators viewing stored passwords in plaintext) are the labelling guide's own §1 example of a
   conflict, and P-06/P-14 follows from existing labels. Several Dependent "false positives" have the guide's own
   REQ-301/REQ-302 shape (§7). Until the team adjudicates them, strict precision understates the system.
2. **Real model errors remain**: REQ-009/REQ-016 (Google OAuth vs OAuth2) is called Dependent although the guide
   names it as a refinement; P-18/REQ-035 (archive before deleting vs delete after 12 months) and P-04/P-28 (reject
   over 100 MB vs retry a failed upload) are called conflicts; REQ-006/REQ-008 — the guide's own Dependent example —
   is never found; the "written to the security log" duplicates of P-32 are missed in every version.

The labelled set is small (one pair moves a category's score by 5–25 points), so treat every difference of one or two
pairs as noise.

## 7. For the annotators — findings the labels do not cover

Not scored. Each would move strict precision if the team agrees (labelling guide §10).

| Pair | Model says | Why it may be right |
|---|---|---|
| REQ-002/REQ-024, P-11/REQ-024 | Conflicting | the guide's §1 example: encrypted at rest vs administrators reading plaintext |
| REQ-038/REQ-043, P-12/REQ-038 | Conflicting | "exported reports contain only anonymised data" vs a user exporting their own (identifying) data |
| REQ-044 and REQ-045 vs REQ-003 and REQ-031; P-10/REQ-044, P-10/REQ-045 | Dependent | showing the last successful sign-in uses the recorded sign-ins (guide REQ-301/302 shape) |
| P-02/P-18, P-18/P-31 | Dependent | archiving "at the end of its retention period" uses the period the other sets, as in the labelled P-18/REQ-034 |
| REQ-008/REQ-039 | Dependent | a report listing each user's e-mail uses the stored e-mail address |
| REQ-027/REQ-050 | Dependent (v2) | unlocking "when the user completes a password reset" relies on the reset e-mail |

## 8. Cost

A document run of the planted SRS now plans 42 one-vs-many calls instead of 28, the posts 41 instead of 22 (372
against 149 candidate pairs for both styles). A full benchmark pair run is 83–85 calls; on Groq's free tier it fits in one key's daily tokens with
little to spare, which is why v3 and the v4 single check were finished on further keys. Settings switch each signal off
(`CANDIDATE_NEAREST_FLOOR=0`, `CANDIDATE_LEXICAL_TOP=0`, `CANDIDATE_OPPOSED_CONCEPTS=false`).

## 9. Reproduce

Free (replays the recordings):

```bash
python eval/run_benchmark.py --candidates hybrid-adr35 --threshold 0.60 --llm none            # retrieval, document
python eval/run_benchmark.py --style post --candidates hybrid-adr35 --threshold 0.60 --llm none
python eval/pair_prompt_eval.py --mode group --group-version v3 --candidates hybrid-adr35 --threshold 0.60 \
    --dependent-gate --split dev --llm replay:eval/reports/group_v3_pack.json \
    --adjudicated eval/benchmark_v2/adjudications_proposed.csv            # --split heldout for held-out
python eval/pair_prompt_eval.py --mode group --group-version v2 --candidates hybrid-adr35 --threshold 0.60 \
    --split dev --llm replay:eval/reports/group_v2_pack.json
python eval/pair_prompt_eval.py --mode group --group-version v1 --threshold 0.60 --split dev \
    --llm replay:eval/reports/group_v1_pack.json                          # the baseline
python eval/single_prompt_eval.py --version v4 --split dev --llm replay:eval/reports/single_v4_pack.json
```

Live (with `LLM_PROVIDER=groq`): the same pair commands with `--llm live --record <pack>`; a run cut off by a rate
limit stops after two groups in a row stay unavailable and is finished with `--llm resume:<pack>`.
