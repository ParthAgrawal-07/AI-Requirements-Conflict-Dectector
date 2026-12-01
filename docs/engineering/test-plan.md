# Testing & QA

**Test Plan, Test Cases, and Bug Tracker Process (revision 5)**

| | |
|---|---|
| **Backend** | Pytest against real PostgreSQL + pgvector and Redis (not sqlite or mocks) |
| **Frontend** | Vitest + React Testing Library |
| **E2E, load, security** | Playwright, load tests, permission and join-code abuse tests |
| **Testers** | Abhyudit (accuracy, backend) · Affan (E2E, performance, security). Every developer owns the unit tests for their code (D8) |
| **Status** | Backend, frontend and E2E suites run in CI on every push (all green on `main`, 24 Nov 2026). Measured results in §8. Accuracy harness and CP2 load test merged; mutation testing started 28 Nov |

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
| US-25 | Join code that is expired, used up or revoked | Rejected with one generic message; attempts limited to 5/min per IP and account |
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

## 8. Measured Results (30 Nov 2026, `main` at `57d7906`)

| Suite | Tool | Result | Coverage |
|---|---|---|---|
| Backend unit + integration | pytest against Postgres+pgvector and Redis | **3,759 passed**, 0 failed, 36 skipped | **93%** statements and branches combined (16,208 statements, 3,302 branches) |
| Frontend unit + component | Vitest + React Testing Library | **209 passed** in 28 files | **78.7%** statements, **77.9%** branches, 69.9% functions |
| End-to-end and accessibility | Playwright (`e2e/`: smoke, join → upload, CP1 collaboration, change request, CP2 full loop, axe accessibility) | Green in the E2E workflow on `main` | — |
| Security | pytest: `tests/security/` (tenant isolation, injection in posts, rate limits, join-code abuse, merge rules) and `tests/realtime/` (WebSocket security, isolation) | Part of the backend run above | — |
| Load | k6 scripts in `load/` | [`load/reports/cp2.md`](../../load/reports/cp2.md) | — |
| Accuracy | `eval/` harness on benchmark v2 | [`eval/reports/final.md`](../../eval/reports/final.md): extraction 60/60; rule checks 16/16 rule-labelled reworded conflicts, 0 false positives; live-model precision/recall not run | — |

**Coverage is not 100%.** Work toward it is on branches that are not merged: `test/parth-coverage` brings
`app/core/tasks.py`, `app/graph/preview.py`, the `app/embeddings` package and
`app/classification/llm_client.py` to 100% statement and branch coverage (and removes the unreachable
`AnthropicTransport`, ADR-31); per-area branches cover further services, API, graph, classification and
frontend modules. Three developer-only frontend pages are meant to be excluded from frontend coverage:
`MapSpike.tsx` (Sprint 0 spike), `Prototypes.tsx` (US-22 low-fidelity prototypes) and `KitPage.tsx`
(component kit preview).

**Mutation testing** (mutmut 2.5.1, five core backend modules, run 1 with the tests on `main`):

| Module | Mutants | Score |
|---|---|---|
| `app/ingestion/segmentation/rules.py` | 36 | 86.1% |
| `app/core/security.py` | 84 | 79.8% |
| `app/lint/engine.py` | 56 | 60.7% |
| `app/consequences/risk.py` | 37 | 51.4% |
| `app/core/permissions.py` (catalogue tests only) | 215 | 2.8% |

Surviving mutants in the lint engine and risk rules were boundary-value gaps (quality bands at 80 and 50,
affected counts at 3 and 10); tests that kill them are written on `test/parth-coverage` (not merged).
`permissions.py` is checked by the permission matrix tests, which run 1 did not use; a re-run with them was
not completed. Remaining survivors are equivalent mutants (type aliases, `frozen=` on dataclasses, `@cache`).
Frontend mutation testing (Stryker) was not run.
