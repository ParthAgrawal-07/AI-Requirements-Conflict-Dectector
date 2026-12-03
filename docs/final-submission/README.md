# IT314 Final Submission — Group 5

**AI Requirements Conflict Detector (CohereSpace)** · IT314 Software Engineering, Autumn 2026–27 · submitted 3 Dec 2026

The parts of the final submission that the rest of the repository does not already hold: sprint details,
testing and what was not completed, as Markdown. Diagrams are the Mermaid sources in each document's
appendix, which GitHub renders.

## Documents

| # | Document | Covers |
|---|---|---|
| 02 | [Sprint Details](5_02_Sprint_Details.md) | Sprints S0–S7: goal, weeks, merge window, stories, points, owners, PRs; a sequence and a class diagram per sprint; deviations from plan |
| 06 | [Unit Testing](5_06_Unit_Testing.md) | pytest and Vitest approach, test doubles, white-box examples (CFG, cyclomatic complexity, basis paths, MC/DC), coverage per package |
| 07 | [System Testing](5_07_System_Testing.md) | 53 black-box and 30 acceptance test cases with story, steps, expected result and the automated test that runs each |
| 08 | [GUI Testing](5_08_GUI_Testing.md) | 55 GUI cases (Vitest + React Testing Library), 20 Playwright end-to-end cases including axe accessibility, manual QA checklist |
| 09 | [Mutation Testing](5_09_Mutation_Testing.md) | mutmut (backend, 73.9% over 10 modules) and Stryker (frontend, 79.67% over 9 files), survivors and equivalent mutants |
| 10 | [Non-Functional Testing](5_10_NonFunctional_Testing.md) | k6 load, NFR-03 on the live site, security cases including the TLS scan, accessibility, fault injection, AI accuracy, NFR verification matrix |
| 11 | [Not Completed](5_11_Not_Completed.md) | 13 deferred stories, FRs and NFRs not met or not measured, open PRs, plan to close |

Not copied here because the repository already holds their content: 01 Requirements
([`docs/planning/v5/`](../planning/v5/), [`requirements-spec.md`](../engineering/requirements-spec.md)), 03–05 design
([`system-design.md`](../engineering/system-design.md), [`object-design.md`](../engineering/object-design.md),
[`diagrams.md`](../engineering/diagrams.md)), 13 Contribution ([`history.md`](../engineering/history.md)), and the
presentation, demo script and index (12, 14, 15).

## Which code the documents describe

The documents were written against `main` at `57d7906` (29 Nov 2026), with measurements taken on three commits;
each figure names the one it ran on:

| Commit | Measured on it |
|---|---|
| `57d7906` (29 Nov, #130) | Coverage snapshot, mutation testing |
| `9018402` (2 Dec, #138) | Local coverage with branches, k6 load, NFR-01/NFR-38 rules-only timings, production smoke test, NFR-03 |
| `6e73ffc` (2 Dec, #141) | CI test results (backend 4,789 passed, 99% statements; frontend 660; E2E 31 + 3 skipped) |

Four more PRs merged after that (#154–#157, ending at `782fad8`). The tests were re-measured on `782fad8`
on 3 Dec 2026: see [`docs/testing/README.md`](../testing/README.md). The evidence summaries the documents cite
(`evidence/...`) are in [`docs/testing/evidence/`](../testing/evidence/).

## Corrections since submission

The Markdown follows the submitted documents. Where a fact changed after submission, the Markdown version carries a dated "Update, 3 Dec 2026" note (document 02, Sprint 7) and this table records it.

| Document | Says | What the code and evidence show |
|---|---|---|
| 07 AT-03, 08 (E2E) | The CP2 full-loop Playwright spec passes in the E2E workflow | `e2e/cp2_full_loop.spec.ts` is skipped in CI unless `E2E_LLM=1` (it needs a model key on the stack), so it is one of the 3 skipped E2E tests. The backend steps of the loop are covered by backend tests |
| 10, 11 (also 03, 05, 15) | The product embeds with `bge-small-en-v1.5` (ADR-31), so the accuracy runs (`all-MiniLM-L6-v2`) did not use the production embedder | The product embeds with `all-MiniLM-L6-v2` at `57d7906`, `6e73ffc` and `782fad8` (`app/embeddings/model.py`, ADR-33); `bge-small-en-v1.5` was measured and not adopted. The accuracy runs therefore did use the production embedder |
| 02 §1.1, §9 | Sprint 7 "In progress", merge window to 29 Nov | Complete; merge window to 2 Dec (#131–#157); updated in the Markdown version |
