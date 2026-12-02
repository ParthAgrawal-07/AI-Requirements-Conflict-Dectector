# Hand-off signal (handoff-v1) — benchmark v2, hand-off checks: live

## 1. Labelled dependencies

| pair (r1 depends on r2) | split | hand-off fires | direction right | evidence | hybrid candidate |
|---|---|---|---|---|---|
| REQ-006 → REQ-008 | dev | yes | yes | an e-mail address to send to | yes |
| REQ-027 → REQ-008 | dev | yes | yes | an e-mail address to send to | no |
| REQ-017 → REQ-013 | dev | yes | yes | the period configured for | yes |
| REQ-050 → REQ-040 | dev | yes | yes | a locked account | yes |
| P-15 → REQ-040 | dev | yes | yes | when an account is locked | yes |
| P-15 → REQ-041 | dev | yes | yes | when an account is locked | yes |
| P-16 → REQ-005 | dev | yes | yes | where multi-factor authentication is enabled | yes |
| P-16 → REQ-019 | dev | no | — | — | yes |
| P-18 → REQ-034 | dev | yes | yes | when an audit log entry reaches | yes |
| P-19 → REQ-027 | dev | yes | yes | if a password reset email bounces | yes |
| REQ-046 → REQ-047 | heldout | yes | yes | an e-mail address to send to | yes |
| REQ-048 → REQ-049 | heldout | no | — | — | yes |
| P-14 → REQ-049 | heldout | no | — | — | yes |
| P-17 → REQ-046 | heldout | yes | yes | monthly usage report | yes |

## 2. Where it fires

30 pairs (9 outside the hybrid candidates). By label: Dependent 11, unlabelled 19.

Pairs outside the candidates it would add: REQ-008/REQ-027 (Dependent), REQ-008/REQ-046 (unlabelled), REQ-017/REQ-034 (unlabelled), REQ-017/REQ-058 (unlabelled), REQ-027/REQ-047 (unlabelled), P-02/REQ-017 (unlabelled), P-15/REQ-008 (unlabelled), P-15/REQ-047 (unlabelled), P-31/REQ-017 (unlabelled).

## 3. Dependent verdicts under each policy (recorded verdicts, end to end, strict)

`hand-off as finding`: today's gate, plus a Dependent finding wherever the hand-off fires and the AI said None or never saw the pair — an upper bound for a verifier that confirms every hand-off; it overrides no Conflicting or Duplicate verdict.

| policy | split | Dependent found | false Dependent | precision | recall |
|---|---|---|---|---|---|
| no gate | dev | 5/10 | 10 | 0.33 | 0.50 |
| no gate | heldout | 3/4 | 7 | 0.30 | 0.75 |
| today's gate | dev | 5/10 | 5 | 0.50 | 0.50 |
| today's gate | heldout | 3/4 | 4 | 0.43 | 0.75 |
| gate + hand-off | dev | 5/10 | 6 | 0.45 | 0.50 |
| gate + hand-off | heldout | 3/4 | 4 | 0.43 | 0.75 |
| hand-off as finding | dev | 10/10 | 10 | 0.50 | 1.00 |
| hand-off as finding | heldout | 4/4 | 15 | 0.21 | 1.00 |
| gate + verified hand-off | dev | 9/10 | 6 | 0.60 | 0.90 |
| gate + verified hand-off | heldout | 4/4 | 6 | 0.40 | 1.00 |

## 4. The AI's verdict on each labelled dependency (before the gate)

| pair | split | AI said | similarity | hand-off fires |
|---|---|---|---|---|
| REQ-006/REQ-008 | dev | None | 0.72 | yes |
| REQ-027/REQ-008 | dev | not a candidate | — | yes |
| REQ-017/REQ-013 | dev | Dependent | 0.77 | yes |
| REQ-050/REQ-040 | dev | Dependent | 0.72 | yes |
| P-15/REQ-040 | dev | None | 0.50 | yes |
| P-15/REQ-041 | dev | None | 0.49 | yes |
| P-16/REQ-005 | dev | Dependent | 0.74 | yes |
| P-16/REQ-019 | dev | Dependent | 0.72 | no |
| P-18/REQ-034 | dev | Dependent | 0.72 | yes |
| P-19/REQ-027 | dev | None | 0.58 | yes |
| REQ-046/REQ-047 | heldout | Dependent | 0.67 | yes |
| REQ-048/REQ-049 | heldout | Dependent | 0.83 | no |
| P-14/REQ-049 | heldout | Dependent | 0.69 | no |
| P-17/REQ-046 | heldout | None | 0.59 | yes |
