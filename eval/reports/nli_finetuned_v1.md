# NLI cross-encoder — eval/nli/model/nli-req-deberta (fine-tuned v1)

4950 pairs (all); hybrid candidates at threshold 0.6.

## 1. Separation (strict labels)

| split | category | positives | pairs | AUC NLI | AUC similarity | AP NLI | AP similarity |
|---|---|---|---|---|---|---|---|
| dev (all pairs) | Conflicting | 15 | 2472 | 0.973 | 0.969 | 0.449 | 0.152 |
| dev (all pairs) | Duplicate | 14 | 2472 | 0.927 | 0.991 | 0.848 | 0.350 |
| heldout (all pairs) | Conflicting | 10 | 2478 | 0.988 | 0.969 | 0.674 | 0.373 |
| heldout (all pairs) | Duplicate | 4 | 2478 | 0.745 | 0.998 | 0.419 | 0.351 |
| all (all pairs) | Conflicting | 25 | 4950 | 0.978 | 0.970 | 0.539 | 0.193 |
| all (all pairs) | Duplicate | 18 | 4950 | 0.886 | 0.994 | 0.669 | 0.340 |
| dev (candidates) | Conflicting | 15 | 207 | 0.921 | 0.694 | 0.584 | 0.160 |
| dev (candidates) | Duplicate | 14 | 207 | 0.925 | 0.890 | 0.884 | 0.351 |
| heldout (candidates) | Conflicting | 10 | 165 | 0.960 | 0.846 | 0.785 | 0.378 |
| heldout (candidates) | Duplicate | 4 | 165 | 0.735 | 0.974 | 0.520 | 0.351 |
| all (candidates) | Conflicting | 25 | 372 | 0.935 | 0.756 | 0.662 | 0.200 |
| all (candidates) | Duplicate | 18 | 372 | 0.881 | 0.915 | 0.748 | 0.341 |

## 2. P(contradiction) cut-offs on the candidates (measured, not proposed)

| split | cut-off | flagged | true conflicts flagged | conflicts | precision | recall |
|---|---|---|---|---|---|---|
| dev | > 0.5 | 12 | 8 | 15 | 0.667 | 0.533 |
| dev | > 0.85 | 10 | 6 | 15 | 0.600 | 0.400 |
| heldout | > 0.5 | 10 | 7 | 10 | 0.700 | 0.700 |
| heldout | > 0.85 | 9 | 7 | 10 | 0.778 | 0.700 |
| all | > 0.5 | 22 | 15 | 25 | 0.682 | 0.600 |
| all | > 0.85 | 19 | 13 | 25 | 0.684 | 0.520 |

## 3. Ranking the candidates — pairs sent before every labelled pair is sent

| style | category | candidates | by similarity | by NLI |
|---|---|---|---|---|
| document | Conflicting | 189 | 165 | 67 |
| document | Duplicate | 189 | 19 | 178 |
| post | Conflicting | 183 | 166 | 44 |
| post | Duplicate | 183 | 66 | 83 |

## 4. A new signal (S7) — labelled pairs the hybrid candidates miss

| pair | truth | split | similarity | P(contradiction) | mutual entailment |
|---|---|---|---|---|---|
| REQ-008/REQ-027 | Dependent | dev | 0.50 | 0.000 | 0.000 |

| P(contradiction) > | extra pairs it would add | labelled conflicts among them |
|---|---|---|
| 0.3 | 24 | 0 |
| 0.5 | 10 | 0 |
| 0.7 | 6 | 0 |
| 0.85 | 5 | 0 |
| 0.95 | 4 | 0 |

## 5. Every labelled conflict, lowest P(contradiction) first

| pair | split | candidate | similarity | P(c) A→B | P(c) B→A | mean |
|---|---|---|---|---|---|---|
| REQ-002/REQ-012 | dev | yes | 0.50 | 0.000 | 0.000 | 0.000 |
| REQ-036/REQ-037 | dev | yes | 0.51 | 0.000 | 0.000 | 0.000 |
| REQ-021/REQ-023 | dev | yes | 0.91 | 0.000 | 0.000 | 0.000 |
| REQ-034/REQ-035 | heldout | yes | 0.81 | 0.000 | 0.001 | 0.000 |
| REQ-020/REQ-032 | dev | yes | 0.71 | 0.000 | 0.001 | 0.000 |
| REQ-024/REQ-028 | dev | yes | 0.62 | 0.000 | 0.001 | 0.000 |
| P-11/REQ-012 | heldout | yes | 0.35 | 0.001 | 0.000 | 0.001 |
| REQ-004/REQ-032 | dev | yes | 0.73 | 0.000 | 0.001 | 0.001 |
| REQ-038/REQ-039 | heldout | yes | 0.68 | 0.009 | 0.048 | 0.029 |
| P-07/REQ-037 | dev | yes | 0.54 | 0.331 | 0.003 | 0.167 |
| P-08/REQ-027 | dev | yes | 0.76 | 0.352 | 0.998 | 0.675 |
| P-01/REQ-032 | dev | yes | 0.57 | 0.997 | 0.645 | 0.821 |
| P-13/REQ-024 | dev | yes | 0.52 | 0.911 | 0.933 | 0.922 |
| P-02/REQ-035 | heldout | yes | 0.71 | 0.984 | 1.000 | 0.992 |
| P-07/REQ-036 | dev | yes | 0.78 | 0.998 | 0.987 | 0.993 |
| P-31/REQ-035 | heldout | yes | 0.77 | 0.985 | 1.000 | 0.993 |
| P-06/REQ-048 | heldout | yes | 0.73 | 0.997 | 0.993 | 0.995 |
| P-03/REQ-023 | dev | yes | 0.81 | 0.996 | 0.998 | 0.997 |
| P-02/REQ-034 | heldout | yes | 0.84 | 1.000 | 0.997 | 0.998 |
| P-03/REQ-021 | dev | yes | 0.77 | 0.997 | 1.000 | 0.999 |
| P-06/REQ-049 | heldout | yes | 0.76 | 0.998 | 0.999 | 0.999 |
| P-04/REQ-026 | dev | yes | 0.66 | 0.999 | 1.000 | 0.999 |
| P-02/P-31 | heldout | yes | 0.86 | 1.000 | 0.999 | 0.999 |
| P-31/REQ-034 | heldout | yes | 0.87 | 0.999 | 1.000 | 0.999 |
| P-05/REQ-059 | dev | yes | 0.82 | 0.999 | 1.000 | 1.000 |
