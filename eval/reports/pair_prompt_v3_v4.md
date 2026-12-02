# Pair prompts v3 and v4 (Dependent) — measured, not adopted

US-05, NFR-21. Owner: Bansil. Script: `eval/pair_prompt_eval.py`; recorded runs in `eval/reports/pair_v*_dev.json`
(scores) and `pair_v3_pack.json` / `pair_v4_pack.json` (the model's replies, re-scorable offline with
`--llm replay:<pack>`).

## Why a v3

Three Dependent candidates came back None under the released pair prompt (v2): REQ-050 → REQ-040 (unlocking
presupposes locking), P-18 → REQ-034 (archiving at the end of retention relies on the retention period),
P-16 → REQ-019. v2's Dependent section says "requirements where one simply triggers or complements the other are
None", which reads exactly like these presuppositions.

## `pair_v3`

`pair_v3` replaces **only** the Dependent section (`dependent_v2.txt`: dependency as presupposition — uses what the
other provides, acts on a state it creates, adds to a feature it introduces — with a subsumption guard from the
labelling guide); a test checks that the Conflicting and Duplicate text is byte-for-byte unchanged. Evaluated on the
candidate pairs (pre-filter misses are the same for every prompt and left out), dev split, Groq `gpt-oss-120b`, all 46
answered:

| dev (46 candidates) | Conflicting P / R | Duplicate P / R | Dependent P / R | Direction right | Macro F1 |
|---|---|---|---|---|---|
| v2 | 1.00 / 1.00 | 1.00 / 0.82 | 0.50 / 0.50 | 2 of 3 | 0.800 |
| v3 | 1.00 / 1.00 | 1.00 / 0.73 | 0.50 / 0.83 | 5 of 5 | 0.822 |

v3 finds two of the three presuppositions and gets every direction right, but adds new false positives of two kinds:
dependence on a **basic capability** (logging successful or failed logins "depends on" authenticating users,
REQ-001/003, REQ-001/010) and a **specialisation** of the other (Google OAuth "depends on" OAuth2, REQ-009/016 — a
subsumption, None by the labelling guide). The run also shows plain run-to-run variance: P-32/REQ-010 went from
Duplicate to None although the Duplicate section is identical. A gain of +0.02 from a few pairs is within that noise,
so **pairs stay on v2** (`PROMPT_VERSION = "v2"`) and the held-out split was not spent.

## `pair_v4`

v4 keeps v3's definition and adds the two exclusions above (no dependence on the system's basic capabilities; a more
specific case of the other is a refinement), with examples from an unrelated domain (`dependent_v3.txt`). Groq's daily
cap left 4 of the 46 dev pairs unanswered, so the three versions are compared on the **42 pairs all of them
answered**:

| dev (42 shared candidates) | Conflicting P / R | Duplicate P / R | Dependent P / R | Direction right | Macro F1 |
|---|---|---|---|---|---|
| v2 | 1.00 / 1.00 | 1.00 / 0.78 | 0.50 / 0.60 | 2 of 3 | 0.807 |
| v3 | 1.00 / 1.00 | 1.00 / 0.78 | 0.44 / 0.80 | 4 of 4 | 0.815 |
| v4 | 1.00 / 1.00 | 1.00 / 0.78 | 0.44 / 0.80 | 4 of 4 | 0.815 |

The exclusions changed **no** prediction: the model still calls logging logins dependent on authenticating users and
Google OAuth dependent on OAuth2 when told not to. Both rewrites trade one Dependent false positive for one more found
dependency — a one-pair difference that a single re-run can produce — so the second v2 run planned to measure noise
was not worth its quota. **Pairs stay on v2**; v3 and v4 remain in the code (`PAIR_SECTION_OVERRIDES` in
`app/classification/prompting.py`), switched off, for comparison.

## What would help next

What would move Dependent further is not wording: the remaining disagreements (does recording failed logins depend on
authentication? does Google OAuth depend on OAuth2?) are judgement calls a second annotator should settle in the labels
first, and retrieval (ADR-30's signals) decides which dependencies reach the model at all.
