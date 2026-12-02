# Live classification run — document and post style (final report §4)

| | |
|---|---|
| **Requirements** | NFR-21 (accuracy per category), US-05, US-07, US-09 |
| **Model** | Groq `openai/gpt-oss-120b`, prompts **v2**, context pack **on** |
| **Pre-filter** | `all-MiniLM-L6-v2`, top-*k* 10, threshold **0.70** (the new default, ADR-33) |
| **Data** | (A) planted SRS, 60 requirements; (B) 40 post-style requirements against the planted SRS as baseline; all labels (dev + held-out) |
| **Runs** | `python eval/run_benchmark.py --llm live --context-pack on --clarify --threshold 0.70 --record eval/reports/final_doc_pack.json --json eval/reports/final_doc_live.json` and `--style post` without `--clarify` (`final_post_pack.json`, `final_post_live.json`), with `LLM_PROVIDER=groq` |
| **Re-score free** | the same flags with `--llm replay:<pack file>` |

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

## Next steps — measured changes, not blind ones

1. **`single_v3` prompt.** (a) Define Ambiguous as a word or phrase with several reasonable readings that lead to
   different implementations or tests — vague qualifiers, unbounded quantities, undefined comparatives — and say a
   specific technical or domain term is not vague; (b) send a missing parameter (who, when, which formats, how much)
   to Incomplete; (c) anchor confidence with one or two contrasting examples.
2. **Dependent.** Look at the five post-style misses for a retrieval signal (ADR-30), and at the two misclassified
   candidates for the prompt section.

Evaluate each on the **dev** split against these runs (re-scored for free with `replay:`), keep v2 if it does not
win, and report the held-out split once.
