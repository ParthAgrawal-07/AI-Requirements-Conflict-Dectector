# Embedding model and similarity threshold — re-evaluation

| | |
|---|---|
| **Requirements** | US-05 (candidate recall), US-06 (threshold), NFR-37 (recall by layer); ADR-31, ADR-33 |
| **Data** | benchmark v2: planted SRS (document style, 20 labelled issue pairs, 21 labelled non-issue pairs) and component B posts (post style, 37 issue pairs, 8 non-issue pairs), dev and held-out splits |
| **Run** | `python eval/threshold_sweep.py --json eval/reports/s6_embedding_threshold.json` (no LLM, free) |
| **Measured** | candidate pairs sent to the classifier (= LLM pair calls) and candidate recall, top-*k* = 10 |

## Why

ADR-31 chose `BAAI/bge-small-en-v1.5` and said the 0.75 threshold "was chosen for MiniLM and must be re-tuned". The
code never switched: every report since Sprint 2 ran `all-MiniLM-L6-v2` at 0.75, where the embedding pre-filter
passes **half** of the labelled issue pairs (final report §2). The three planted conflicts still missed are
"semantic and below the threshold".

## Results

Candidate pairs / recall (all labelled issue pairs). Full table, with dev and held-out columns, in the JSON.

| Threshold | Document, MiniLM | Document, bge-small | Posts, MiniLM | Posts, bge-small |
|---|---|---|---|---|
| 0.60 | 91 / 0.85 | 387 / 0.95 | 58 / 0.76 | 325 / 0.97 |
| 0.65 | 65 / 0.80 | 383 / 0.95 | 45 / 0.73 | 266 / 0.97 |
| **0.70** | **42 / 0.70** | 270 / 0.95 | **31 / 0.65** | 136 / 0.92 |
| 0.75 (old default) | 30 / 0.50 | 83 / 0.75 | 22 / 0.49 | 56 / 0.73 |
| 0.80 | 16 / 0.40 | 36 / 0.70 | 10 / 0.27 | 23 / 0.51 |

**Model.** bge-small scores everything higher (median similarity of non-issue pairs 0.75 against MiniLM's 0.58),
so thresholds are not comparable; compare at the same cost instead. At ~40 document candidates both reach 0.70;
at ~85, MiniLM 0.85 against bge 0.75; at ~57 post candidates, MiniLM 0.76 against bge 0.73; at ~22, 0.49 against
0.51. Separation of issues from non-issues (AUC): document 0.71 against 0.71, posts 0.95 against 0.91. **bge-small
is not better on this data**, and switching would re-embed every vector — so MiniLM stays (ADR-33).

**Threshold.** Tuned on the dev split: 0.75 → 0.70 raises dev recall from 0.43 to 0.71 (document) and 0.44 to 0.60
(posts) for 12 and 9 more pair calls; below 0.70 the dev gain per call falls. Held-out check at 0.70: document
0.67 (unchanged), posts 0.75 (from 0.58). **New projects start at 0.70** (`SIMILARITY_THRESHOLD_DEFAULT`, migration
0012b); existing projects keep their value, and a manager can still tune it (US-06).

## Limits

The labelled set is small (20 and 37 issue pairs), so a single pair moves recall by 3–5 points. Candidate recall is
the ceiling for the AI layer, not its accuracy: precision and recall per category still need a live model run
(final report §4). Rule checks (US-58) catch some conflicts below any threshold and are not counted here.
