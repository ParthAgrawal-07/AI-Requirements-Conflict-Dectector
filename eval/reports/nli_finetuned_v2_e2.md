# NLI cross-encoder — eval/nli/model/nli-req-deberta-v2/epoch-2

4950 pairs (all); hybrid candidates at threshold 0.6.

## 1. Separation (strict labels)

| split | category | positives | pairs | AUC NLI | AUC similarity | AP NLI | AP similarity |
|---|---|---|---|---|---|---|---|
| dev (all pairs) | Conflicting | 15 | 2472 | 0.973 | 0.969 | 0.463 | 0.152 |
| dev (all pairs) | Duplicate | 14 | 2472 | 0.888 | 0.991 | 0.685 | 0.350 |
| heldout (all pairs) | Conflicting | 10 | 2478 | 0.988 | 0.969 | 0.726 | 0.373 |
| heldout (all pairs) | Duplicate | 4 | 2478 | 0.868 | 0.998 | 0.551 | 0.351 |
| all (all pairs) | Conflicting | 25 | 4950 | 0.979 | 0.970 | 0.524 | 0.193 |
| all (all pairs) | Duplicate | 18 | 4950 | 0.884 | 0.994 | 0.629 | 0.340 |
| dev (candidates) | Conflicting | 15 | 207 | 0.922 | 0.694 | 0.530 | 0.160 |
| dev (candidates) | Duplicate | 14 | 207 | 0.879 | 0.890 | 0.761 | 0.351 |
| heldout (candidates) | Conflicting | 10 | 165 | 0.966 | 0.846 | 0.800 | 0.378 |
| heldout (candidates) | Duplicate | 4 | 165 | 0.853 | 0.974 | 0.595 | 0.351 |
| all (candidates) | Conflicting | 25 | 372 | 0.941 | 0.756 | 0.598 | 0.200 |
| all (candidates) | Duplicate | 18 | 372 | 0.872 | 0.915 | 0.693 | 0.341 |

## 2. P(contradiction) cut-offs on the candidates (measured, not proposed)

| split | cut-off | flagged | true conflicts flagged | conflicts | precision | recall |
|---|---|---|---|---|---|---|
| dev | > 0.5 | 26 | 12 | 15 | 0.462 | 0.800 |
| dev | > 0.85 | 16 | 9 | 15 | 0.562 | 0.600 |
| heldout | > 0.5 | 21 | 8 | 10 | 0.381 | 0.800 |
| heldout | > 0.85 | 15 | 8 | 10 | 0.533 | 0.800 |
| all | > 0.5 | 47 | 20 | 25 | 0.426 | 0.800 |
| all | > 0.85 | 31 | 17 | 25 | 0.548 | 0.680 |

## 3. Ranking the candidates — pairs sent before every labelled pair is sent

| style | category | candidates | by similarity | by NLI |
|---|---|---|---|---|
| document | Conflicting | 189 | 165 | 74 |
| document | Duplicate | 189 | 19 | 177 |
| post | Conflicting | 183 | 166 | 46 |
| post | Duplicate | 183 | 66 | 91 |

## 4. A new signal (S7) — labelled pairs the hybrid candidates miss

| pair | truth | split | similarity | P(contradiction) | mutual entailment |
|---|---|---|---|---|---|
| REQ-008/REQ-027 | Dependent | dev | 0.50 | 0.000 | 0.000 |

| P(contradiction) > | extra pairs it would add | labelled conflicts among them |
|---|---|---|
| 0.3 | 271 | 0 |
| 0.5 | 49 | 0 |
| 0.7 | 13 | 0 |
| 0.85 | 10 | 0 |
| 0.95 | 9 | 0 |

## 5. Every labelled conflict, lowest P(contradiction) first

| pair | split | candidate | similarity | P(c) A→B | P(c) B→A | mean |
|---|---|---|---|---|---|---|
| P-08/REQ-027 | dev | yes | 0.76 | 0.000 | 0.002 | 0.001 |
| REQ-021/REQ-023 | dev | yes | 0.91 | 0.046 | 0.010 | 0.028 |
| REQ-034/REQ-035 | heldout | yes | 0.81 | 0.000 | 0.075 | 0.038 |
| REQ-036/REQ-037 | dev | yes | 0.51 | 0.002 | 0.289 | 0.146 |
| P-11/REQ-012 | heldout | yes | 0.35 | 1.000 | 0.000 | 0.500 |
| REQ-002/REQ-012 | dev | yes | 0.50 | 0.005 | 1.000 | 0.502 |
| REQ-020/REQ-032 | dev | yes | 0.71 | 0.999 | 0.084 | 0.541 |
| REQ-004/REQ-032 | dev | yes | 0.73 | 1.000 | 0.334 | 0.667 |
| P-02/P-31 | heldout | yes | 0.86 | 1.000 | 0.897 | 0.949 |
| REQ-024/REQ-028 | dev | yes | 0.62 | 1.000 | 0.986 | 0.993 |
| P-01/REQ-032 | dev | yes | 0.57 | 1.000 | 0.994 | 0.997 |
| P-02/REQ-034 | heldout | yes | 0.84 | 1.000 | 0.998 | 0.999 |
| P-07/REQ-037 | dev | yes | 0.54 | 1.000 | 0.998 | 0.999 |
| P-13/REQ-024 | dev | yes | 0.52 | 1.000 | 1.000 | 1.000 |
| P-06/REQ-048 | heldout | yes | 0.73 | 1.000 | 1.000 | 1.000 |
| P-06/REQ-049 | heldout | yes | 0.76 | 1.000 | 1.000 | 1.000 |
| P-07/REQ-036 | dev | yes | 0.78 | 1.000 | 1.000 | 1.000 |
| P-31/REQ-034 | heldout | yes | 0.87 | 1.000 | 1.000 | 1.000 |
| REQ-038/REQ-039 | heldout | yes | 0.68 | 1.000 | 1.000 | 1.000 |
| P-02/REQ-035 | heldout | yes | 0.71 | 1.000 | 1.000 | 1.000 |
| P-03/REQ-021 | dev | yes | 0.77 | 1.000 | 1.000 | 1.000 |
| P-03/REQ-023 | dev | yes | 0.81 | 1.000 | 1.000 | 1.000 |
| P-04/REQ-026 | dev | yes | 0.66 | 1.000 | 1.000 | 1.000 |
| P-05/REQ-059 | dev | yes | 0.82 | 1.000 | 1.000 | 1.000 |
| P-31/REQ-035 | heldout | yes | 0.77 | 1.000 | 1.000 | 1.000 |
