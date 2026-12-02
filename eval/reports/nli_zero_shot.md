# NLI zero-shot — cross-encoder/nli-deberta-v3-base

4950 pairs (all); hybrid candidates at threshold 0.6.

## 1. Separation (strict labels)

| split | category | positives | pairs | AUC NLI | AUC similarity | AP NLI | AP similarity |
|---|---|---|---|---|---|---|---|
| dev (all pairs) | Conflicting | 15 | 2472 | 0.811 | 0.969 | 0.025 | 0.152 |
| dev (all pairs) | Duplicate | 14 | 2472 | 0.990 | 0.991 | 0.502 | 0.350 |
| heldout (all pairs) | Conflicting | 10 | 2478 | 0.840 | 0.969 | 0.017 | 0.373 |
| heldout (all pairs) | Duplicate | 4 | 2478 | 0.999 | 0.998 | 0.643 | 0.351 |
| all (all pairs) | Conflicting | 25 | 4950 | 0.823 | 0.970 | 0.019 | 0.193 |
| all (all pairs) | Duplicate | 18 | 4950 | 0.991 | 0.994 | 0.488 | 0.340 |
| dev (candidates) | Conflicting | 15 | 207 | 0.784 | 0.694 | 0.197 | 0.160 |
| dev (candidates) | Duplicate | 14 | 207 | 0.969 | 0.890 | 0.682 | 0.351 |
| heldout (candidates) | Conflicting | 10 | 165 | 0.793 | 0.846 | 0.162 | 0.378 |
| heldout (candidates) | Duplicate | 4 | 165 | 0.995 | 0.974 | 0.804 | 0.351 |
| all (candidates) | Conflicting | 25 | 372 | 0.787 | 0.756 | 0.170 | 0.200 |
| all (candidates) | Duplicate | 18 | 372 | 0.977 | 0.915 | 0.695 | 0.341 |

## 2. P(contradiction) cut-offs on the candidates (measured, not proposed)

| split | cut-off | flagged | true conflicts flagged | conflicts | precision | recall |
|---|---|---|---|---|---|---|
| dev | > 0.5 | 120 | 14 | 15 | 0.117 | 0.933 |
| dev | > 0.85 | 84 | 11 | 15 | 0.131 | 0.733 |
| heldout | > 0.5 | 104 | 10 | 10 | 0.096 | 1.000 |
| heldout | > 0.85 | 71 | 9 | 10 | 0.127 | 0.900 |
| all | > 0.5 | 224 | 24 | 25 | 0.107 | 0.960 |
| all | > 0.85 | 155 | 20 | 25 | 0.129 | 0.800 |

## 3. Ranking the candidates — pairs sent before every labelled pair is sent

| style | category | candidates | by similarity | by NLI |
|---|---|---|---|---|
| document | Conflicting | 189 | 165 | 145 |
| document | Duplicate | 189 | 19 | 16 |
| post | Conflicting | 183 | 166 | 96 |
| post | Duplicate | 183 | 66 | 30 |

## 4. A new signal (S7) — labelled pairs the hybrid candidates miss

| pair | truth | split | similarity | P(contradiction) | mutual entailment |
|---|---|---|---|---|---|
| REQ-008/REQ-027 | Dependent | dev | 0.50 | 0.592 | 0.000 |

| P(contradiction) > | extra pairs it would add | labelled conflicts among them |
|---|---|---|
| 0.3 | 2920 | 0 |
| 0.5 | 2298 | 0 |
| 0.7 | 1460 | 0 |
| 0.85 | 1332 | 0 |
| 0.95 | 1195 | 0 |

## 5. Every labelled conflict, lowest P(contradiction) first

| pair | split | candidate | similarity | P(c) A→B | P(c) B→A | mean |
|---|---|---|---|---|---|---|
| P-08/REQ-027 | dev | yes | 0.76 | 0.002 | 0.008 | 0.005 |
| P-01/REQ-032 | dev | yes | 0.57 | 1.000 | 0.004 | 0.502 |
| REQ-021/REQ-023 | dev | yes | 0.91 | 0.990 | 0.062 | 0.526 |
| REQ-034/REQ-035 | heldout | yes | 0.81 | 0.086 | 0.993 | 0.540 |
| P-03/REQ-023 | dev | yes | 0.81 | 0.999 | 0.305 | 0.652 |
| REQ-036/REQ-037 | dev | yes | 0.51 | 0.992 | 0.972 | 0.982 |
| P-06/REQ-049 | heldout | yes | 0.76 | 0.996 | 0.975 | 0.986 |
| P-02/P-31 | heldout | yes | 0.86 | 0.999 | 0.984 | 0.991 |
| P-31/REQ-034 | heldout | yes | 0.87 | 0.990 | 0.998 | 0.994 |
| P-02/REQ-034 | heldout | yes | 0.84 | 0.997 | 0.995 | 0.996 |
| P-03/REQ-021 | dev | yes | 0.77 | 0.997 | 0.999 | 0.998 |
| P-06/REQ-048 | heldout | yes | 0.73 | 0.996 | 1.000 | 0.998 |
| REQ-004/REQ-032 | dev | yes | 0.73 | 1.000 | 0.997 | 0.998 |
| P-31/REQ-035 | heldout | yes | 0.77 | 0.998 | 1.000 | 0.999 |
| REQ-024/REQ-028 | dev | yes | 0.62 | 1.000 | 0.999 | 0.999 |
| P-02/REQ-035 | heldout | yes | 0.71 | 0.999 | 1.000 | 0.999 |
| P-04/REQ-026 | dev | yes | 0.66 | 0.999 | 1.000 | 0.999 |
| P-07/REQ-037 | dev | yes | 0.54 | 1.000 | 0.999 | 0.999 |
| REQ-020/REQ-032 | dev | yes | 0.71 | 1.000 | 0.999 | 0.999 |
| REQ-002/REQ-012 | dev | yes | 0.50 | 1.000 | 1.000 | 1.000 |
| P-07/REQ-036 | dev | yes | 0.78 | 1.000 | 1.000 | 1.000 |
| P-11/REQ-012 | heldout | yes | 0.35 | 1.000 | 1.000 | 1.000 |
| P-13/REQ-024 | dev | yes | 0.52 | 1.000 | 1.000 | 1.000 |
| REQ-038/REQ-039 | heldout | yes | 0.68 | 1.000 | 1.000 | 1.000 |
| P-05/REQ-059 | dev | yes | 0.82 | 1.000 | 1.000 | 1.000 |
