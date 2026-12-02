# NLI cross-encoder — eval/nli/model/nli-req-deberta-v2/epoch-1

4950 pairs (all); hybrid candidates at threshold 0.6.

## 1. Separation (strict labels)

| split | category | positives | pairs | AUC NLI | AUC similarity | AP NLI | AP similarity |
|---|---|---|---|---|---|---|---|
| dev (all pairs) | Conflicting | 15 | 2472 | 0.959 | 0.969 | 0.536 | 0.152 |
| dev (all pairs) | Duplicate | 14 | 2472 | 0.937 | 0.991 | 0.710 | 0.350 |
| heldout (all pairs) | Conflicting | 10 | 2478 | 0.988 | 0.969 | 0.711 | 0.373 |
| heldout (all pairs) | Duplicate | 4 | 2478 | 0.951 | 0.998 | 0.559 | 0.351 |
| all (all pairs) | Conflicting | 25 | 4950 | 0.970 | 0.970 | 0.588 | 0.193 |
| all (all pairs) | Duplicate | 18 | 4950 | 0.940 | 0.994 | 0.645 | 0.340 |
| dev (candidates) | Conflicting | 15 | 207 | 0.907 | 0.694 | 0.607 | 0.160 |
| dev (candidates) | Duplicate | 14 | 207 | 0.930 | 0.890 | 0.805 | 0.351 |
| heldout (candidates) | Conflicting | 10 | 165 | 0.971 | 0.846 | 0.810 | 0.378 |
| heldout (candidates) | Duplicate | 4 | 165 | 0.939 | 0.974 | 0.629 | 0.351 |
| all (candidates) | Conflicting | 25 | 372 | 0.934 | 0.756 | 0.676 | 0.200 |
| all (candidates) | Duplicate | 18 | 372 | 0.931 | 0.915 | 0.730 | 0.341 |

## 2. P(contradiction) cut-offs on the candidates (measured, not proposed)

| split | cut-off | flagged | true conflicts flagged | conflicts | precision | recall |
|---|---|---|---|---|---|---|
| dev | > 0.5 | 28 | 12 | 15 | 0.429 | 0.800 |
| dev | > 0.85 | 19 | 10 | 15 | 0.526 | 0.667 |
| heldout | > 0.5 | 21 | 9 | 10 | 0.429 | 0.900 |
| heldout | > 0.85 | 14 | 8 | 10 | 0.571 | 0.800 |
| all | > 0.5 | 49 | 21 | 25 | 0.429 | 0.840 |
| all | > 0.85 | 33 | 18 | 25 | 0.545 | 0.720 |

## 3. Ranking the candidates — pairs sent before every labelled pair is sent

| style | category | candidates | by similarity | by NLI |
|---|---|---|---|---|
| document | Conflicting | 189 | 165 | 83 |
| document | Duplicate | 189 | 19 | 52 |
| post | Conflicting | 183 | 166 | 57 |
| post | Duplicate | 183 | 66 | 57 |

## 4. A new signal (S7) — labelled pairs the hybrid candidates miss

| pair | truth | split | similarity | P(contradiction) | mutual entailment |
|---|---|---|---|---|---|
| REQ-008/REQ-027 | Dependent | dev | 0.50 | 0.000 | 0.000 |

| P(contradiction) > | extra pairs it would add | labelled conflicts among them |
|---|---|---|
| 0.3 | 394 | 0 |
| 0.5 | 84 | 0 |
| 0.7 | 20 | 0 |
| 0.85 | 16 | 0 |
| 0.95 | 11 | 0 |

## 5. Every labelled conflict, lowest P(contradiction) first

| pair | split | candidate | similarity | P(c) A→B | P(c) B→A | mean |
|---|---|---|---|---|---|---|
| P-08/REQ-027 | dev | yes | 0.76 | 0.000 | 0.001 | 0.000 |
| REQ-036/REQ-037 | dev | yes | 0.51 | 0.004 | 0.142 | 0.073 |
| REQ-021/REQ-023 | dev | yes | 0.91 | 0.227 | 0.035 | 0.131 |
| REQ-034/REQ-035 | heldout | yes | 0.81 | 0.002 | 0.581 | 0.291 |
| P-11/REQ-012 | heldout | yes | 0.35 | 1.000 | 0.000 | 0.500 |
| REQ-020/REQ-032 | dev | yes | 0.71 | 0.997 | 0.039 | 0.518 |
| REQ-002/REQ-012 | dev | yes | 0.50 | 0.074 | 1.000 | 0.537 |
| REQ-004/REQ-032 | dev | yes | 0.73 | 1.000 | 0.730 | 0.865 |
| P-01/REQ-032 | dev | yes | 0.57 | 1.000 | 0.905 | 0.952 |
| P-02/P-31 | heldout | yes | 0.86 | 1.000 | 0.952 | 0.976 |
| REQ-024/REQ-028 | dev | yes | 0.62 | 1.000 | 0.994 | 0.997 |
| P-02/REQ-034 | heldout | yes | 0.84 | 1.000 | 0.995 | 0.997 |
| P-07/REQ-037 | dev | yes | 0.54 | 1.000 | 0.997 | 0.999 |
| P-06/REQ-048 | heldout | yes | 0.73 | 0.999 | 1.000 | 0.999 |
| P-13/REQ-024 | dev | yes | 0.52 | 1.000 | 0.999 | 0.999 |
| P-07/REQ-036 | dev | yes | 0.78 | 1.000 | 0.999 | 1.000 |
| P-06/REQ-049 | heldout | yes | 0.76 | 1.000 | 1.000 | 1.000 |
| P-31/REQ-034 | heldout | yes | 0.87 | 1.000 | 1.000 | 1.000 |
| P-02/REQ-035 | heldout | yes | 0.71 | 1.000 | 1.000 | 1.000 |
| P-03/REQ-021 | dev | yes | 0.77 | 1.000 | 1.000 | 1.000 |
| P-03/REQ-023 | dev | yes | 0.81 | 1.000 | 1.000 | 1.000 |
| P-31/REQ-035 | heldout | yes | 0.77 | 1.000 | 1.000 | 1.000 |
| REQ-038/REQ-039 | heldout | yes | 0.68 | 1.000 | 1.000 | 1.000 |
| P-04/REQ-026 | dev | yes | 0.66 | 1.000 | 1.000 | 1.000 |
| P-05/REQ-059 | dev | yes | 0.82 | 1.000 | 1.000 | 1.000 |
