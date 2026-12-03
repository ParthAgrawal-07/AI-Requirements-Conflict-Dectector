# Testing & QA

**Test Plan, Test Cases, and Bug Tracker Process (revision 5)**

| | |
|---|---|
| **Backend** | Pytest against real PostgreSQL + pgvector and Redis (not sqlite or mocks) |
| **Frontend** | Vitest + React Testing Library |
| **E2E, load, security** | Playwright, load tests, permission and join-code abuse tests |
| **Testers** | Abhyudit (accuracy, backend) · Affan (E2E, performance, security). Every developer owns the unit tests for their code (D8) |
| **Status** | Backend, frontend and E2E suites run in CI on every push; all green on `main` at `782fad8` (3 Dec 2026). Measured results in §8; full results and evidence in [`docs/testing/`](../testing/README.md) |

---

## 1. Test Strategy

| Level | Tooling | Focus | Owner |
|---|---|---|---|
| Unit | Pytest, Vitest | Parsers, segmentation, permission catalogue, lint patterns, risk rules, fidelity checker, components | Each developer |
| Database | Pytest + real Postgres | Schema, `CHECK`s, triggers, migrations up and down, models in sync with migrations | Abhyudit |
| API | Pytest + HTTP client | Every endpoint: happy path, a **404** for another workspace, a **403** for a missing permission | Abhyudit |
| Contract / schema | Pydantic validation tests | LLM output never reaches the DB unless schema-valid (FR-15) | Keval |
| Accuracy | Labelled benchmark + evaluation harness | Precision, recall, F1 per category; recall below the similarity threshold; with and without the context pack | Abhyudit |
| E2E | Playwright | Join with a code → upload → findings; composer → live map; change request → merge | Affan |
| Real-time | WebSocket tests | Delivery, tenant isolation over sockets, socket closed on removal within 5 s (NFR-27) | Affan |
| Load | Load tests | NFR-24, NFR-25, NFR-26, NFR-32, NFR-33 | Affan, Dhavni didi |
| Security | Permission matrix, abuse tests | Permission × default role; join-code expiry, use limit, brute force; rate limits; injection in posts | Affan, Madhav |
| Accessibility | Manual + automated checks | WCAG 2.1 AA on core flows; never colour alone (NFR-29) | Affan |
| Usability | US-22 sessions | Low-fidelity prototypes; onboarding within 5 minutes (NFR-31) | Abhyudit, Affan, Abhijeet |

## 2. Testing Plan by Sprint

| Sprint | Abhyudit (accuracy, backend) | Affan (E2E, performance, security) |
|---|---|---|
| S0 | Benchmark v2 plan | Playwright skeleton, permission matrix |
| S1 | API tests for upload and extraction; labelling | Permission tests; join-code expiry, use limit, brute force; E2E join → upload |
| S2 | First accuracy run; usability sessions | WebSocket tests; custom-role tests; usability sessions |
| S3 | **CP1 accuracy report**, with and without the context pack | **CP1 E2E**; map freshness (NFR-32) |
| S4 | Affected sets; auto-issue owners | Self-approval, merge permission, needs update, compliance sign-off |
| S5 | **CP2 recall report** (AI, rules, missed); **suggestion correctness study** (analysts rate 30 suggestions; compared with acceptance) | **Load test** NFR-24–26, 32, 33; CP2 E2E |
| S6 | Regression; final accuracy; change-log sentences match deltas; SRS fidelity check | Security, accessibility, production smoke (with Madhav) |
| S7 | Demo data validation | Bug bash |

From Sprint 3 work is divided by feature ([Sprint Plan §2.1](../planning/v5/IT314_RCD_Sprint_Plan_v5.md#21-from-sprint-3-features-not-layers)):
each feature owner writes the unit and API tests for their feature's backend and UI, so the testers' column
above is cross-feature work only. Abhyudit and Affan also own features (for example US-31 requirement runs,
US-10 finding review) and test those like any other owner.

## 3. Sample Test Cases by Story

| Story | Test case | Expected result |
|---|---|---|
| US-01 | Upload a `.exe` renamed to `.pdf` | Rejected with a specific error; nothing stored (FR-02, CR-16) |
| US-01 | Upload a file above the configured size limit (default 25 MB) | Rejected before processing begins |
| US-01 | A member without `baseline.manage` uploads "as baseline" | 403; uploading "as proposals" with `doc.upload` succeeds |
| US-02 | Upload an SRS with printed IDs (e.g. REQ-014, REQ-001-A) | IDs preserved verbatim; items without a printed ID stored without one (DR-03) |
| US-02 | A segment the extractor is unsure about | Kept and marked `needs_review` with reasons, never dropped |
| US-60 | Start analysis on a project in `setup` | Refused with `409 project_in_setup`, naming the missing context fields |
| US-60 | Confirm the last required brief field | Project becomes `active`; AI-drafted fields stay labelled until confirmed |
| US-19 | Sign up without a valid join code | Rejected with one generic message (NFR-35) |
| US-27 | Any route, for every permission × default role | Allowed exactly when the catalogue grants it; another workspace's resource is 404 (ADR-12) |
| US-25 | Join code that is expired, used up or revoked | Rejected with one generic message; attempts limited to 10 per 600 s (`JOIN_ATTEMPTS_PER_WINDOW`, `JOIN_ATTEMPT_WINDOW_SECONDS`); a valid code after the limit is still refused |
| US-05 | Two requirements with contradictory numeric constraints ("2 s" vs "10 s") | Conflicting, both IDs cited |
| US-05 | Same wording in different sections | Duplicate, not Conflicting |
| US-05 | A requirement using a vague term ("fast") | Ambiguous with the vague term identified, from the pattern catalogue (DR-07) |
| US-58 | Conflicting numeric limits worded too differently for the similarity filter | Caught by a rule check, source **Rule**, not dropped if the LLM disagrees |
| US-05 (ADR-30) | Reworded conflict below the similarity threshold (REQ-028/024 hashed vs plaintext; REQ-036/037 at most 3 vs any number; REQ-038/039 anonymised vs names) | Becomes a candidate through a rule signal (S4/S5) and reaches the classifier; its signals are recorded |
| US-05 (ADR-30) | Same limit, different subject (REQ-004/020: admin vs guest, both 5 min) | May be a candidate; no quantity-clash note; classified None |
| US-05 (ADR-30) | Printed IDs and standard names ("REQ-014", "AES-256") | Never read as quantities |
| US-31 | Clean live-analysis result | Reads "No issues detected by analysis — analysis can miss conflicts" with **Raise a concern** (DR-21) |
| US-14 | A requirement posted while two browsers show the map | Both show the new node and edge within 2 s without reload (NFR-32) |
| US-35 | Proposer approves their own change request | Approval does not count (SX-13) |
| US-35 | Proposal edited after approval | Earlier approvals dismissed; merge blocked until re-approved (FR-98) |
| US-35 | Competing merge on the same requirement | The other request shows **needs update** (FR-89) |
| US-18 | A finding or change involves a protected requirement | Never auto-resolved or merged without compliance sign-off (FR-21) |
| US-61 | Publish an SRS where a baseline requirement is missing or reworded | Fidelity check fails and blocks publishing (DR-25) |
| US-61 | Narrative section contains a "shall" sentence not in the baseline | Fidelity check fails |

## 4. Accuracy Validation (NFR-21, NFR-22, NFR-37, NFR-39)

Accuracy is measured as precision, recall and F1 **per category** on a labelled benchmark, not an aggregate "agreement" figure (ADR-05).

- **Benchmark v2:** the planted-conflict SRS, 40 post-style requirements and 10 scripted change requests with known affected sets and owners; document-style and post-style items reported separately.
- **Candidate recall comes first (ADR-30):** from Sprint 2 the report gives candidate recall per category, for the reworded subset, per signal (ablation), embedding-only vs hybrid, and candidate volume; the Sprint 2 gate is 100 % on the 8 planted conflicts and ≥ 95 % on all pairwise labels at ≤ 10 % of all pairs ([`conflict-detection-strategy.md`](conflict-detection-strategy.md) §8).
- **Recall is the headline number** (US-05), including planted conflicts worded differently enough to fall **below the similarity threshold**; the report shows how many each layer caught (similarity + AI, rule checks) and how many were missed (NFR-37).
- **Context ablation:** each category with and without the context pack at CP1 and in the final report (NFR-39).
- **Suggestions:** distribution of the six structured outcomes per category, plus an expert-rated correctness score on at least 30 suggestions, because acceptance is not correctness (NFR-36).
- In use, the share of human-raised findings that AI and rules had not flagged ("AI misses") is tracked per category.

## 5. Definition of Done (testing items)

- Unit tests for new logic; an API test per new endpoint, including a 404 test for another workspace and a 403 test for a missing permission.
- CI green: ruff, mypy, pytest, Vitest, Playwright smoke, migration up/down.
- No requirement or message text in audit rows or notification payloads (CR-04).
- AI content labelled; statuses use icon or text as well as colour (NFR-29).

## 6. Bug Tracker Process

- GitHub Issues, labelled by area (ingestion, context, embeddings, classification, clarification/consequences, real-time/graph, auth/permissions, frontend, devops) to match the ownership split in `architecture.md`.
- Severity labels: blocker (breaks a checkpoint or the final demo), major, minor, polish.
- Every bug tied to a US-ID or FR-ID where applicable.
- Bugs found in US-22 usability sessions are logged against the relevant story before implementation continues.

## 7. Reliability Test Notes (NFR-07, NFR-09)

- Simulate LLM API failures: retry up to 3 times with exponential backoff, then record the pair or run as failed (gap G1), never drop it.
- Budget exhausted: the run shows "waiting for budget" and resumes later (NFR-28).
- WebSocket disconnect: the client re-syncs by REST from its `since` cursor or `graph_revision`.
- Backups cover requirement data, messages and audit logs; the restore procedure is documented.

## 8. Measured Results (`main` at `782fad8`, 3 Dec 2026)

`782fad8` is PR #157, the last merge before the deadline. Full results, history and evidence:
[`docs/testing/README.md`](../testing/README.md).

| Suite | Tool | Result | Coverage |
|---|---|---|---|
| Backend unit + integration | pytest against Postgres+pgvector and Redis | **4,790 passed**, 0 failed (CI, run 46966726048) | **99%** of statements in CI (17,544 statements, 115 missed); **99.34%** statements, **98.27%** branches (3,640 of 3,704), 99.16% combined with branches (local) |
| Frontend unit + component | Vitest + React Testing Library | **660 passed** in 61 files (CI) | **99.23%** statements, **98.00%** branches, 97.90% functions (local; CI collects none) |
| End-to-end and accessibility | Playwright (`e2e/`: smoke, join → upload, CP1 collaboration, change request, CP2 full loop, axe accessibility) | **31 passed, 3 skipped** of 34 in CI; the CP2 full loop is skipped without a model key (`E2E_LLM`) | — |
| Security | pytest: `tests/security/` (tenant isolation, injection in posts, rate limits, join-code abuse, merge rules) and `tests/realtime/`; `pip-audit` | Part of the backend run; `pip-audit` finds no known vulnerabilities | — |
| Mutation | mutmut (backend), Stryker (frontend), on code equal to `57d7906` | Backend **73.9%** over 10 modules (695 of 941); frontend **79.67%** over 9 files (388 of 487) | — |
| Load | k6 scripts in `load/` | Re-run on `9018402`, rules-only: NFR-24, -25, -26, -32 pass; the snapshot under a reconnect storm misses NFR-02 (p95 5.59 s vs 2 s) — [`load_test_summary.md`](../testing/evidence/load/load_test_summary.md), earlier [`load/reports/cp2.md`](../../load/reports/cp2.md) | — |
| Accuracy | `eval/` harness on benchmark v2 | Live model ([`accuracy_hybrid.md`](../../eval/reports/accuracy_hybrid.md) §6): recall 73/82 = 0.89, strict precision 0.75, Dependent weak (held-out F1 0.55). Extraction 60/60; rule checks 16/16 rule-labelled reworded conflicts, 0 false positives ([`final.md`](../../eval/reports/final.md)) | — |

**Coverage is not 100%.** The remaining backend statements are mostly code merged on 1–2 Dec (#134, #138, #147,
#153); the per-module list is in [`docs/testing/README.md`](../testing/README.md#backend-modules-below-100-of-statements-ci).
The frontend excludes three developer-only pages (`MapSpike.tsx`, `Prototypes.tsx`, `KitPage.tsx`) and two
type-only modules from coverage (`frontend/vite.config.ts`).

**Not done:** a manual WCAG 2.1 AA audit (the automated axe checks run in E2E), the 30-suggestion correctness study
(NFR-36, needs human raters), and the US-22 usability-session numbers.

**Earlier measurements** (30 Nov, `57d7906`): backend 3,759 passed, 93% statements and branches; frontend 209
passed, 78.7% statements. Mutation run 1 (five modules, tests on `main`) is superseded by the 10-module run above;
detail in [`mutation_testing.md`](../testing/evidence/mutation_testing.md).
