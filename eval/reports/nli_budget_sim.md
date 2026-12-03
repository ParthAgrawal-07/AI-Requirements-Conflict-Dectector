# Budget simulation — candidate order under a classification budget

372 hybrid candidates (document 189, posts 183); verdicts replayed from group_v3_pack.json; rule checks always on; strict labels, end to end. tp/fn counts per split.

## dev

| order | budget | pairs | calls | Conflicting found (P) | Duplicate found (P) | Dependent found (P) |
|---|---|---|---|---|---|---|
| similarity | 25% | 93 | 37 | 10/15 (0.91) | 9/14 (1.00) | 5/10 (0.62) |
| similarity | 50% | 186 | 59 | 14/15 (0.88) | 11/14 (1.00) | 5/10 (0.50) |
| similarity | 75% | 279 | 74 | 14/15 (0.82) | 11/14 (1.00) | 5/10 (0.50) |
| similarity | 100% | 372 | 81 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| v2 contradiction | 25% | 93 | 39 | 15/15 (0.83) | 4/14 (1.00) | 1/10 (0.33) |
| v2 contradiction | 50% | 186 | 57 | 15/15 (0.79) | 5/14 (1.00) | 3/10 (0.43) |
| v2 contradiction | 75% | 279 | 73 | 15/15 (0.79) | 7/14 (1.00) | 4/10 (0.50) |
| v2 contradiction | 100% | 372 | 80 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| zero-shot contradiction | 25% | 93 | 38 | 14/15 (0.93) | 1/14 (1.00) | 0/10 (0.00) |
| zero-shot contradiction | 50% | 186 | 58 | 15/15 (0.83) | 3/14 (1.00) | 0/10 (0.00) |
| zero-shot contradiction | 75% | 279 | 72 | 15/15 (0.79) | 5/14 (1.00) | 1/10 (0.50) |
| zero-shot contradiction | 100% | 372 | 82 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| v2 conflict or zero-shot duplicate | 25% | 93 | 41 | 15/15 (0.88) | 7/14 (1.00) | 1/10 (0.33) |
| v2 conflict or zero-shot duplicate | 50% | 186 | 61 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.56) |
| v2 conflict or zero-shot duplicate | 75% | 279 | 69 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.56) |
| v2 conflict or zero-shot duplicate | 100% | 372 | 80 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| fusion: v2 + zero-shot duplicate + similarity | 25% | 93 | 42 | 11/15 (0.92) | 10/14 (1.00) | 3/10 (0.50) |
| fusion: v2 + zero-shot duplicate + similarity | 50% | 186 | 61 | 15/15 (0.79) | 11/14 (1.00) | 4/10 (0.44) |
| fusion: v2 + zero-shot duplicate + similarity | 75% | 279 | 72 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| fusion: v2 + zero-shot duplicate + similarity | 100% | 372 | 81 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 25% | 93 | 42 | 12/15 (0.92) | 11/14 (1.00) | 4/10 (0.57) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 50% | 186 | 57 | 15/15 (0.88) | 11/14 (1.00) | 4/10 (0.44) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 75% | 279 | 70 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 100% | 372 | 82 | 15/15 (0.79) | 11/14 (1.00) | 5/10 (0.50) |
| random (mean of 50) | 25% | 93 | 45 | 9.1/15 (0.90) | 2.7/14 (0.98) | 1.1/10 (0.44) |
| random (mean of 50) | 50% | 186 | 64 | 11.0/15 (0.85) | 5.7/14 (1.00) | 2.3/10 (0.52) |
| random (mean of 50) | 75% | 279 | 75 | 13.0/15 (0.83) | 8.5/14 (1.00) | 3.6/10 (0.48) |
| random (mean of 50) | 100% | 372 | 82 | 15.0/15 (0.79) | 11.0/14 (1.00) | 5.0/10 (0.50) |

## heldout

| order | budget | pairs | calls | Conflicting found (P) | Duplicate found (P) | Dependent found (P) |
|---|---|---|---|---|---|---|
| similarity | 25% | 93 | 37 | 8/10 (0.80) | 4/4 (1.00) | 2/4 (0.67) |
| similarity | 50% | 186 | 59 | 9/10 (0.82) | 4/4 (1.00) | 3/4 (0.43) |
| similarity | 75% | 279 | 74 | 9/10 (0.75) | 4/4 (1.00) | 3/4 (0.43) |
| similarity | 100% | 372 | 81 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| v2 contradiction | 25% | 93 | 39 | 10/10 (0.77) | 1/4 (1.00) | 0/4 (0.00) |
| v2 contradiction | 50% | 186 | 57 | 10/10 (0.71) | 3/4 (1.00) | 0/4 (0.00) |
| v2 contradiction | 75% | 279 | 73 | 10/10 (0.71) | 4/4 (1.00) | 2/4 (0.33) |
| v2 contradiction | 100% | 372 | 80 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| zero-shot contradiction | 25% | 93 | 38 | 10/10 (0.83) | 0/4 (0.00) | 0/4 (0.00) |
| zero-shot contradiction | 50% | 186 | 58 | 10/10 (0.83) | 1/4 (1.00) | 0/4 (0.00) |
| zero-shot contradiction | 75% | 279 | 72 | 10/10 (0.71) | 3/4 (1.00) | 1/4 (0.25) |
| zero-shot contradiction | 100% | 372 | 82 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| v2 conflict or zero-shot duplicate | 25% | 93 | 41 | 10/10 (0.77) | 3/4 (1.00) | 0/4 (0.00) |
| v2 conflict or zero-shot duplicate | 50% | 186 | 61 | 10/10 (0.77) | 4/4 (1.00) | 0/4 (0.00) |
| v2 conflict or zero-shot duplicate | 75% | 279 | 69 | 10/10 (0.77) | 4/4 (1.00) | 2/4 (0.33) |
| v2 conflict or zero-shot duplicate | 100% | 372 | 80 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| fusion: v2 + zero-shot duplicate + similarity | 25% | 93 | 42 | 9/10 (0.90) | 4/4 (1.00) | 0/4 (0.00) |
| fusion: v2 + zero-shot duplicate + similarity | 50% | 186 | 61 | 9/10 (0.69) | 4/4 (1.00) | 3/4 (0.43) |
| fusion: v2 + zero-shot duplicate + similarity | 75% | 279 | 72 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| fusion: v2 + zero-shot duplicate + similarity | 100% | 372 | 81 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 25% | 93 | 42 | 9/10 (0.82) | 4/4 (1.00) | 1/4 (0.25) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 50% | 186 | 57 | 9/10 (0.69) | 4/4 (1.00) | 2/4 (0.33) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 75% | 279 | 70 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 100% | 372 | 82 | 10/10 (0.71) | 4/4 (1.00) | 3/4 (0.43) |
| random (mean of 50) | 25% | 93 | 45 | 7.8/10 (0.89) | 1.1/4 (0.72) | 0.7/4 (0.41) |
| random (mean of 50) | 50% | 186 | 64 | 8.3/10 (0.81) | 2.0/4 (0.94) | 1.4/4 (0.40) |
| random (mean of 50) | 75% | 279 | 75 | 9.3/10 (0.76) | 3.0/4 (0.98) | 2.2/4 (0.42) |
| random (mean of 50) | 100% | 372 | 82 | 10.0/10 (0.71) | 4.0/4 (1.00) | 3.0/4 (0.43) |

## First labelled conflict in each order (position among the analysis's candidates)

| order | document | posts |
|---|---|---|
| similarity | 4 | 2 |
| v2 contradiction | 1 | 1 |
| zero-shot contradiction | 8 | 1 |
| v2 conflict or zero-shot duplicate | 1 | 1 |
| fusion: v2 + zero-shot duplicate + similarity | 16 | 1 |
| fusion: v2 + v2 duplicate + similarity (app, ADR-38) | 10 | 3 |
