# Checkpoint 1 Accuracy Report — document-style and post-style, with and without the context pack

| | |
|---|---|
| **Owner** | Abhyudit (QA — accuracy) · reviewers Keval (classification, clarification prompt), Heet (candidates), Madhav (questions) |
| **Requirements** | NFR-21 (per category, document- and post-style separately), NFR-39 (with and without the context pack), US-09 (a question for every Ambiguous finding), US-31 |
| **Benchmark** | Component A: `eval/benchmark_v2/srs_planted.docx` + `labels.csv` (60 requirements, 55 labels). **Component B (new):** `posts.csv` (40 post-style requirements in the composer's EARS templates, five authors, five groups) + `posts_labels.csv` (56 labels) + `brief.json` (the confirmed project context) |
| **Code** | prompts **v2** (classification), **clarify-v1** (questions); embedder `all-MiniLM-L6-v2`; top-*k* = 10 |
| **Runner** | `eval/run_benchmark.py` — `--style document|post`, `--context-pack off|on`, `--clarify` |
| **Date** | Sprint 3, day 9 |

## 1. What was measured, and what was not

| Stage | Document style (A) | Post style (B) |
|---|---|---|
| Extraction | ✅ 60 of 60, every printed ID kept | n/a (posts are typed, not extracted) |
| Candidate pre-filter | ✅ measured (§2) | ✅ measured (§2) |
| Classification, context pack **off** | ⬜ needs `GEMINI_API_KEY` (§3) | ⬜ needs `GEMINI_API_KEY` (§3) |
| Classification, context pack **on** | ⬜ needs `GEMINI_API_KEY` (§3) | ⬜ needs `GEMINI_API_KEY` (§3) |
| Clarification questions (US-09) | ⬜ needs `GEMINI_API_KEY` (§4) | ⬜ needs `GEMINI_API_KEY` (§4) |

The classification and question numbers are left empty rather than estimated: everything in §2 is
real, reproducible and free (§5); §3–§4 take one recorded live run per setting (about 600 LLM
calls in all at the 0.60 threshold, inside one project's monthly budget), after which every
re-score is free with `--llm replay:`.

**Component B in one paragraph.** 40 short requirements written as if posted from the composer by
five people against the SecureDocs baseline (A): 17 conflicts (with A, and one post against
another post), 12 duplicates, 8 dependencies, 6 ambiguous and 5 incomplete requirements, 8 clean
posts, and 8 hard negatives (look-alike pairs that are *not* issues). Labels follow A's own
conventions: a post that restates a requirement also duplicates that requirement's duplicate
(REQ-010/REQ-014), a post that contradicts a value conflicts with every statement of it, and a
stricter rule for a subset (admin sessions) next to a general one is a hard negative, as
REQ-004/REQ-036 is in A. 70/30 dev/held-out split by issue cluster. *Labelled by one person so
far: the second, independent pass and Cohen's kappa (PLAN.md §3, step 2) are still to do.*

## 2. Candidate recall — the ceiling for every pair category

A labelled pair that never becomes a candidate can never be classified, so this is the upper bound
on recall for Conflicting, Duplicate and Dependent. Real model, exact cosine.

**Document style (A)** — unchanged since Sprint 2, re-run for this report:

| Threshold | Candidate pairs | Recall, all 20 | Conflicting (8) | Duplicate (6) | Dependent (6) |
|---|---|---|---|---|---|
| **0.75** (current default) | 30 | **50%** | 2 | 6 | 2 |
| **0.60** | 91 | **85%** | 6 | 6 | 5 |

**Post style (B)** — each post against the 60 baseline requirements and the other 39 posts:

| Threshold | Candidate pairs (LLM calls) | Recall, all 37 | Conflicting (17) | Duplicate (12) | Dependent (8) |
|---|---|---|---|---|---|
| **0.75** (current default) | 22 | **49%** | 10 | 8 | 0 |
| 0.70 | 31 | 65% | 12 | 9 | 3 |
| 0.65 | 45 | 73% | 13 | 10 | 4 |
| **0.60** | 58 | **76%** | 13 | 11 | 4 |
| 0.55 | 82 | 86% | 14 | 12 | 6 |
| 0.50 | 117 | 95% | 16 | 12 | 7 |

**Missed at 0.60 (post style):** P-01–REQ-032, P-07–REQ-037, P-11–REQ-012, P-13–REQ-024
(Conflicting); P-10–REQ-003 (Duplicate); P-15–REQ-040, P-15–REQ-041, P-17–REQ-046, P-19–REQ-027
(Dependent).

### Findings

1. **Posts behave like the document at the default: about half the issues never reach the
   classifier at 0.75** (49% vs. 50%). The live check of a post is only as good as its pre-filter.
2. **Dependencies are invisible at 0.75 for posts (0 of 8).** A post that builds on a requirement
   ("When an account is locked, email the owner" → REQ-040 "lock an account…") shares the
   subject, not the wording. 0.55 finds 6 of 8.
3. **The dissimilar-sounding conflicts repeat** across styles: encryption vs. plaintext
   preferences (P-11–REQ-012, the same blind spot as REQ-002–REQ-012 in A) and hashing vs.
   viewing passwords (P-13–REQ-024). No threshold catches them cheaply — the case for the rule
   checks of US-58 (Sprint 5).
4. **A post costs little.** At 0.60 a post meets 1.5 candidates on average (58 pairs for 40 posts)
   plus its single check: about 2.5 LLM calls per post before re-asks — the live-analysis budget
   is not the constraint, recall is.

### Recommendation (for Heet and Keval; unchanged from Sprint 2, now with post-style evidence)

Lower the project default `similarity_threshold` from **0.75 to 0.60**: +36 points of recall on
the document, +27 on posts, for three times the calls on a full document and about 2.5 calls per
post. Confirm with the classification run (§3) before changing the default: the extra candidates
must not cost more precision than they buy recall.

## 3. Classification — precision, recall and F1 per category

*Fill from the recorded runs (§5). Threshold used: ______ · prompt version v2 · split: held-out.*
A pair category's recall cannot exceed its candidate recall in §2.

### 3.1 Document style (A)

| Category | Pack off P / R / F1 | Pack on P / R / F1 | Δ F1 |
|---|---|---|---|
| Conflicting | | | |
| Duplicate | | | |
| Dependent | | | |
| Ambiguous | | | |
| Incomplete | | | |

LLM calls off / on: ____ / ____ · failed after 3 re-asks (G1): ____ / ____

### 3.2 Post style (B)

| Category | Pack off P / R / F1 | Pack on P / R / F1 | Δ F1 |
|---|---|---|---|
| Conflicting | | | |
| Duplicate | | | |
| Dependent | | | |
| Ambiguous | | | |
| Incomplete | | | |

LLM calls off / on: ____ / ____ · failed after 3 re-asks (G1): ____ / ____

**What to look for (NFR-39).** The pack carries the summary, the user classes and the glossary
terms the text uses ("Session", "Recycle bin", "Guest"…). It should help where a requirement only
makes sense with the project's vocabulary — guests vs. employees in P-01–REQ-020 (a hard
negative the pack should keep negative), the recycle bin in P-06/P-14 — and should not change
categories that are self-contained (vague words). A drop in precision with the pack on would mean
the model treats the context as requirements; the prompts forbid it, and this table checks it.

## 4. Clarification questions (US-09)

*Fill from the `--clarify` runs (§5).* "Specific" means the generator accepted it: a question
naming the requirement IDs, quoting the vague word for an Ambiguous finding, not a stock phrase.

| Style | Category | Findings | Specific questions | Failed (generic after 2 re-asks, or invalid) |
|---|---|---|---|---|
| Document | Conflicting | | | |
| Document | Ambiguous | | | |
| Document | Incomplete | | | |
| Post | Conflicting | | | |
| Post | Ambiguous | | | |
| Post | Incomplete | | | |

US-09 is done when the Ambiguous rows have no failures. Sample five questions per style into an
appendix and have Madhav rate them: can a QA engineer resolve the finding from the question alone?

## 5. Reproduce

From the repository root, with the backend's dependencies installed (the first run downloads the
embedding model, about 90 MB):

```bash
# §2 — free, no API key
python eval/run_benchmark.py --style document --threshold 0.60 --json eval/reports/cp1_doc_candidates.json
python eval/run_benchmark.py --style post     --threshold 0.60 --json eval/reports/cp1_post_candidates.json

# §3–§4 — four recorded live runs (Gemini, Groq as fall-back; GEMINI_API_KEY / GROQ_API_KEY set)
for style in document post; do for pack in off on; do
  python eval/run_benchmark.py --style $style --context-pack $pack --threshold 0.60 --split heldout \
      --llm live --clarify --record eval/reports/cp1_${style}_${pack}_replies.json \
      --json eval/reports/cp1_${style}_${pack}.json
done; done

# re-score any of them for free (e.g. after a label fix)
python eval/run_benchmark.py --style post --context-pack on --threshold 0.60 --split heldout \
    --llm replay:eval/reports/cp1_post_on_replies.json --clarify
```

Tune on `--split dev` only; this report quotes `--split heldout`. A live run is billed to no
project: the benchmark uses the provider directly (`--llm live` bypasses the project budget).
