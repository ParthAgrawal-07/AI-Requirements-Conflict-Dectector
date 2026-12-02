# One-vs-many pair classification — live measurement

| | |
|---|---|
| **Requirements** | NFR-28 (LLM budget), US-05 (accuracy, recall first), US-31 (posted requirements), US-06 (threshold); ADR-33, ADR-34 |
| **Data** | benchmark v2: planted SRS (document style) and component B posts (post style), every candidate pair at the threshold, dev and held-out together (`--split all`) |
| **Model** | Groq `openai/gpt-oss-120b`, JSON mode, context pack on — the same setting as the per-pair baseline (`pair_v2_all.json`, from `final_doc_pack.json` / `final_post_pack.json`) |
| **Run** | `python eval/pair_prompt_eval.py --mode group --threshold 0.60 --split all --llm live --record eval/reports/group_v1_pack.json --json eval/reports/group_v1_all.json` (with `LLM_PROVIDER=groq`); re-score free with `--llm replay:eval/reports/group_v1_pack.json` |
| **Date** | 9 Nov 2026 |

## Why

Free tiers limit requests: Gemini 2.5 Flash allows 20 a day, Groq 8,000 tokens a minute and 200,000 a day. With one
LLM call per candidate pair, a posted requirement cost up to 11 calls (10 neighbours and the wording check), and a
lower similarity threshold — which finds more real conflicts (`s6_embedding_threshold.md`) — multiplied the calls.
One-vs-many asks a requirement against all its neighbours in one call (`group_v1` prompt).

## Cost

`--dry-run` counts calls and estimated prompt tokens without a model:

| Threshold | Candidate pairs | One call per pair | One vs many |
|---|---|---|---|
| 0.70 | 73 | 73 calls, ~133k prompt tokens | 33 calls, ~79k |
| **0.60** | **149** | 149 calls, ~272k | **50 calls, ~121k** |

The live run at 0.60 made 53 requests: 50 groups, 2 re-asks for verdicts that were missing or invalid, and one group
that the provider rejected once (answered on resume; in the app such a group is now failed visibly, `llm_error`).
Benchmark groups are small (16 of 50 have one pair) because the planted SRS is short; a posted requirement with 10
neighbours is one call instead of ten.

## Accuracy

Precision / recall / F1 on the candidate pairs; macro F1 over the three pair categories.

| Pairs | Mode | Calls | Conflicting | Duplicate | Dependent | Macro F1 | Dependent direction |
|---|---|---|---|---|---|---|---|
| 73 (similarity ≥ 0.70) | one call per pair (baseline) | 73 | 0.94 / 1.00 / 0.97 | 1.00 / 0.87 / 0.93 | 0.57 / 0.57 / 0.57 | 0.823 | 3/4 |
| 73 (similarity ≥ 0.70) | **one vs many** | (in the 50) | 0.94 / 1.00 / 0.97 | 1.00 / 0.80 / 0.89 | 1.00 / 0.57 / 0.73 | **0.862** | 4/4 |
| 76 (0.60 ≤ similarity < 0.70) | one vs many | (in the 50) | 0.75 / 1.00 / 0.86 | 1.00 / 1.00 / 1.00 | 0.29 / 1.00 / 0.44 | 0.767 | 2/2 |
| **149 (all at 0.60)** | **one vs many** | **50** | 0.90 / 1.00 / 0.95 | 1.00 / 0.82 / 0.90 | 0.55 / 0.67 / 0.60 | 0.818 | 6/6 |

* **Same pairs, fewer calls, no loss.** On the pairs a 0.70 threshold sends, classifying them together scores at least
  as well as one at a time: Conflicting is identical, Dependent false positives drop from 3 to 0, one more Duplicate is
  missed (12 of 15 against 13).
* **0.60 pays for itself.** The extra pairs contain 3 conflicts, 2 duplicates and 2 dependencies that 0.70 never sends
  to the model; every planted conflict among the candidates is found (19/19). The cost is 1 false conflict and 5 false
  Dependents, all between 0.64 and 0.68 similarity (REQ-003 and REQ-031 against REQ-044/045, P-10/REQ-045).

## Errors (all 149)

| Pair | Truth | Predicted | Similarity |
|---|---|---|---|
| REQ-003/REQ-044, REQ-003/REQ-045, REQ-031/REQ-044, REQ-031/REQ-045 | None | Dependent | 0.65–0.67 |
| P-10/REQ-045 | None | Dependent | 0.64 |
| P-06/P-14 | None | Conflicting | 0.77 |
| P-18/REQ-035 | None | Conflicting | 0.695 |
| REQ-040/REQ-050, REQ-006/REQ-008, P-18/REQ-034 | Dependent | None | 0.72 |
| REQ-005/REQ-019, P-32/REQ-010, P-32/REQ-014 | Duplicate | None | 0.74–0.79 |

## Limits

* The labelled set is small (45 issue pairs among the 149 candidates): one pair moves a category's F1 by several
  points. The comparison with the baseline is on identical pairs, which makes it fair, not large.
* Measured on one provider and model. Gemini's free tier (20 requests a day) cannot run this benchmark in a day; check
  it when quota allows, with `--llm resume:`.
* Dependent precision on low-similarity pairs is the weak spot; the Dependent prompt work (v3, v4, kept off) applies to
  groups too, because `group_v1` composes the active pair version's category sections.
