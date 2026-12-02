# Live classification run — document and post style (final report §4)

| | |
|---|---|
| **Requirements** | NFR-21 (accuracy per category), US-05, US-07, US-09 |
| **Model** | Groq `openai/gpt-oss-120b`, prompts **v2**, context pack **on** |
| **Pre-filter** | `all-MiniLM-L6-v2`, top-*k* 10, threshold **0.70** (the new default, ADR-33) |
| **Data** | (A) planted SRS, 60 requirements; (B) 40 post-style requirements against the planted SRS as baseline; all labels (dev + held-out) |
| **Runs** | `python eval/run_benchmark.py --llm live --context-pack on --clarify --threshold 0.70 --record eval/reports/final_doc_pack.json --json eval/reports/final_doc_live.json` and `--style post` without `--clarify` (`final_post_pack.json`, `final_post_live.json`), with `LLM_PROVIDER=groq` |
| **Re-score free** | the same flags with `--llm replay:<pack file> --single-prompt v2` (single checks have since moved to v3) |

**Why Groq, not Gemini.** Gemini's free tier allows 20 `gemini-2.5-flash` requests per day per project; they ran
out within the first minutes. Groq's free tier allows 8,000 tokens per minute and 200,000 per day — one document run
uses about that much. Calls that a limit refused were filled in afterwards with `--llm resume:<pack file>` (recorded
replies are reused, only missing prompts are sent), so **no item is missing** from the numbers below. One model and
one setting throughout; Gemini's numbers may differ and are still to measure.

## Results

| Category | (A) Document P / R / F1 | (B) Posts P / R / F1 |
|---|---|---|
| Conflicting | 1.00 / 0.50 / 0.67 (4 of 8) | 0.92 / 0.71 / 0.80 (12 of 17) |
| Duplicate | 1.00 / 0.83 / 0.91 (5 of 6) | 1.00 / 0.67 / 0.80 (8 of 12) |
| Dependent | 0.60 / 0.50 / 0.55 (3 of 6) | 0.50 / 0.12 / 0.20 (1 of 8) |
| Ambiguous | 0.36 / 1.00 / 0.53 (8 of 8, 14 FP) | 0.38 / 1.00 / 0.55 (6 of 6, 10 FP) |
| Incomplete | 0.30 / 0.50 / 0.37 (3 of 6, 7 FP) | 0.29 / 0.40 / 0.33 (2 of 5, 5 FP) |
| Candidate recall (pre-filter) | 0.70 (42 pairs) | 0.65 (31 pairs) |
| LLM calls | 102 | 71 |

**Pairs: retrieval is the bottleneck, not the classifier.** Every conflict that became a candidate was found — 4 of 4
in (A), 12 of 12 in (B) — with one false conflict in all. All missed conflicts are pre-filter misses (A:
REQ-002/012, REQ-024/028, REQ-036/037, REQ-038/039; B: five post pairs), and three of the four in (A) are reachable
only by a person or a rule (final report §3). Duplicates: 5 of 6 and 8 of 9 candidates found, no false positives.
**Dependent is weak on both counts**: in (B) five of seven misses never became candidates and the classifier found
only 1 of 3 that did — the category to work on next, in retrieval (ADR-30's signals) and in its prompt section.

**Single requirements: too eager.** The replay of (A) shows three patterns, and (B) has the same rates:

1. *Ambiguous* is given to specific but undefined terms — "locked", "stay signed in", "machine-readable format",
   "verified email address", "original requirement IDs", "anonymised data" — rather than to vague qualifiers
   ("fast", "user-friendly", "appropriate"), which is what DR-07 means. 11 of the 14 false positives in (A).
2. *Ambiguous* and *Incomplete* are confused: REQ-011 ("multiple document formats"), REQ-022 ("alert") and REQ-030
   (notify on change) are labelled Incomplete and were called Ambiguous.
3. Confidence does not separate right from wrong: almost every flag scored 0.93–0.96, so the project's
   confidence threshold cannot filter them.

The Incomplete false positives (REQ-005 MFA without factors, REQ-016 Google OAuth without flow or mapping, the
logging requirements without fields or retention) are defensible: the label set is conservative, and a reviewer may
well want them. They count as false positives because the labels say "None".

**Clarifications (US-09), (A) only.** 35 of 36 findings got a specific question: Conflicting 4 of 4, Ambiguous 21 of
22, Incomplete 10 of 10. One recorded question was 304 characters and failed the 300-character limit, so it was
re-asked.

## Follow-up 1 — single-requirement prompt v3 (dev split)

`single_v3` (`prompts/single_v3_system.md` with `ambiguous_v2.txt` and `incomplete_v2.txt`) rewrites the two
category sections around the label rubric: Ambiguous needs a vague *qualifier* (subjective quality, unbounded time,
unquantified amount, unmeasurable degree); a technical or domain term is never vague; a general word that leaves a
who / when / which / how much open is Incomplete; design detail (log fields, storage, retention, how a named
standard works) is never "missing"; None is the usual answer. Its examples come from an unrelated domain (orders and
deliveries) and a test checks that no benchmark wording leaked in.

Evaluated with `eval/single_prompt_eval.py` (unlabelled requirements are split dev/held-out by a hash of their ID,
so both splits have negatives). v2 is re-scored from the recordings above; v3 was run live on Groq
(`single_v3_pack.json`), every item answered. Tuned on dev; the held-out split was read **once**, after the prompt
was frozen.

| Split | Version | Ambiguous P / R / F1 | Incomplete P / R / F1 | Macro F1 |
|---|---|---|---|---|
| dev (55) | v2 | 0.43 / 1.00 / 0.61 | 0.60 / 0.33 / 0.43 | 0.517 |
| dev (55) | **v3** | **0.91 / 1.00 / 0.95** | **0.82 / 1.00 / 0.90** | **0.926** |
| held-out (45) | v2 | 0.27 / 1.00 / 0.42 | 0.17 / 1.00 / 0.29 | 0.353 |
| held-out (45) | **v3** | **0.80 / 1.00 / 0.89** | **0.33 / 1.00 / 0.50** | **0.695** |

The over-flagging is largely gone and no recall was lost. The remaining false positives are borderline: "the machine-
readable formats to be supported" (REQ-042/043, P-12), "account lock duration" (REQ-041), "the type of second
factor" (REQ-019) — facts a reviewer might well ask for, which the conservative labels call None. The held-out split
has only 6 positives, so its precision is coarse. **Confidence is still not calibrated** (mean 0.95 on right flags,
0.94 on wrong ones): the anchored scale did not change the model's numbers, so the project's confidence threshold
cannot separate them.

**Status: switched on** — `SINGLE_PROMPT_VERSION = "v3"`; new single findings record `prompt_version = "v3"`, pair
findings keep `"v2"`. `run_benchmark.py --single-prompt v2` replays the document and post runs above exactly.

## Follow-up 2 — Dependent

**Retrieval.** Four of the six Dependent pairs the pre-filter missed are among their requirement's three nearest
neighbours but below 0.70 (similarity 0.58–0.69): a dependency shares the topic, not the wording ("unlock … on
password reset" and "lock after five failed attempts"). Adding each requirement's top-*m* neighbours above a floor
reaches them, but measured on the dev split it costs as many extra LLM calls as lowering the threshold to about
0.60 (document: 64–91 candidates for 11 of 14 dev pairs; posts: 54–58 for 18–19 of 25) — no free gain, so the
candidate rule is unchanged. ADR-30's hybrid signals (shared rare terms, rule facts) are the better route.

**Classification.** Three Dependent candidates came back None: REQ-050 → REQ-040 (unlocking presupposes locking),
P-18 → REQ-034 (archiving at the end of retention relies on the retention period), P-16 → REQ-019. The Dependent
section says "requirements where one simply triggers or complements the other are None", which reads exactly like
these presuppositions. A `pair_v3` should define dependency as *presupposition* (one requirement only makes sense if
the other holds) and keep the trigger example; it needs its own measured run over the pair candidates (~70 calls),
checking that Conflicting and Duplicate precision (1.00 now) do not drop.
