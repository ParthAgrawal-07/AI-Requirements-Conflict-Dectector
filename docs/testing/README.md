# Test Results

**AI Requirements Conflict Detector (CohereSpace)** — measured results on `main` at **`782fad8`** (PR #157, the last
merge before the 3 Dec 2026 deadline), re-measured on 3 Dec 2026, with the history back to the 29 Nov snapshot.

| | |
|---|---|
| **Test plan** | [`docs/engineering/test-plan.md`](../engineering/test-plan.md) (strategy, cases, Definition of Done) |
| **Submission documents** | Unit, system, GUI, mutation and non-functional testing: [`docs/final-submission/`](../final-submission/README.md) 06–10 |
| **Evidence** | [`evidence/`](evidence/) — every figure below names its file |

---

## 1. Latest results (`782fad8`)

| Suite | Where it ran | Result | Coverage |
|---|---|---|---|
| Backend unit + integration (pytest, real PostgreSQL 16 + pgvector and Redis 7) | GitHub Actions, run 46966726048 | **4,790 passed**, 0 failed | **99%** of statements (17,544 statements, 115 missed in 14 modules); CI measures statements only |
| Backend, with branches | Local Docker, 3 Dec | 4,785 passed, 5 skipped (`sample_docs/` not mounted; CI runs them), 0 failed | **99.34%** statements, **98.27%** branches (3,640 of 3,704), 99.16% combined |
| Frontend unit + component (Vitest + React Testing Library) | GitHub Actions, run 46966726048 | **660 passed** in 61 files | not collected in CI |
| Frontend, with coverage | Local, 3 Dec | 659 passed, 1 failed (locale, see §3) | **99.23%** statements, **98.00%** branches, **97.90%** functions, 99.23% lines (141 files) |
| End-to-end (Playwright, Compose stack) | GitHub Actions, run 46966726048 | **31 passed, 3 skipped** of 34; production-mode check 1 passed | — |
| Lint and types | GitHub Actions | ruff, ruff format, mypy (backend); ESLint, `tsc` (frontend): all pass | — |
| Dependency audit | GitHub Actions | `pip-audit`: no known vulnerabilities. `npm` reports 18 advisories in the frontend toolchain (13 moderate, 2 high, 3 critical); CI does not fail on them | — |

Every job of the `Deploy (Azure VM)` workflow passed on `782fad8` (lint and types, backend tests, frontend tests,
E2E, security audit, Docker builds, deploy). Evidence:
[`ci_test_results_main_782fad8.txt`](evidence/ci_test_results_main_782fad8.txt),
[`backend_test_coverage_main_782fad8.txt`](evidence/backend_test_coverage_main_782fad8.txt),
[`frontend_test_coverage_main_782fad8.txt`](evidence/frontend_test_coverage_main_782fad8.txt).

### The three skipped E2E tests

| Spec | Why it is skipped |
|---|---|
| `cp2_full_loop.spec.ts` | Needs a model key on the stack (`E2E_LLM=1`); CI has none. The loop's backend steps (rule conflict → auto issue → suggestions → change request → merge → comparison) are covered by backend tests |
| `smoke.spec.ts` "production hides the API docs and schema" | Only meaningful in production mode; CI runs it separately against the production Caddy configuration, where it passes (the "1 passed" above) |
| `change_request.spec.ts` "change request on a protected requirement needs a compliance approval" | `test.fixme` placeholder; the rule is covered by backend tests (`tests/api/test_compliance.py`, `test_review_merge.py`) |

### Backend modules below 100% of statements (CI)

| Module | Statements | Missed | Cover |
|---|---|---|---|
| `app/core/tasks.py` | 163 | 42 | 74% |
| `app/services/analysis_orchestrator.py` | 340 | 25 | 93% |
| `app/classification/tasks.py` | 282 | 16 | 94% |
| `app/graph/snapshot_cache.py` | 77 | 7 | 91% |
| `app/core/mail.py` | 52 | 5 | 90% |
| `app/classification/preflight.py` | 80 | 3 | 96% |
| `app/graph/api.py` | 54 | 3 | 94% |
| `app/services/change_requests.py` | 194 | 3 | 98% |
| `app/services/processing.py` | 162 | 3 | 98% |
| `app/services/registration.py` | 65 | 3 | 95% |
| `app/consequences/checks.py` | 152 | 2 | 99% |
| `app/api/documents.py` | 46 | 1 | 98% |
| `app/core/database.py` | 45 | 1 | 98% |
| `app/services/membership.py` | 206 | 1 | 99% |

By `git blame`, the largest uncovered blocks are code that landed on 1–2 Dec alongside the coverage work (#150):
interrupted-analysis recovery (#134), one-vs-many task dispatch (#153), the snapshot cache (#138), open sign-up and
its mail (#147).

## 2. History

| Commit (date) | Backend | Frontend | E2E | Evidence |
|---|---|---|---|---|
| `57d7906` (29 Nov, #130) — submission snapshot | 3,759 passed, 36 skipped; 93% statements + branches | 209 passed in 28 files; 78.68% statements, 77.94% branches | green | [document 06](../final-submission/5_06_Unit_Testing.md) |
| `9018402` (2 Dec, #138) | 3,805 passed, 36 skipped; 92% statements + branches | 622 passed; 99.64% statements, 99.14% branches | — | [document 06](../final-submission/5_06_Unit_Testing.md) §6 |
| `6e73ffc` (2 Dec, #141) — CI | 4,789 passed; 99% statements | 660 passed in 61 files | 31 passed, 3 skipped | [CI](evidence/ci_test_results_main_6e73ffc.txt) |
| **`782fad8` (2 Dec, #157)** — CI and local | **4,790 passed; 99% statements**; locally 99.34% statements, 98.27% branches | **660 passed; 99.23% statements, 98.00% branches** | **31 passed, 3 skipped** | §1 |

The frontend went from 209 to 660 tests with the coverage work (#145) and the UX fixes (#141); the backend from
3,759 to 4,790 with #150 (about 670 white-box tests) and the 1–2 Dec features. Coverage is not 100% on either side.

## 3. Known local-only failure

`tests/ux-fixes.test.tsx` › channel dates › "names today and yesterday, and spells out any other day" fails on a
Windows machine set to English (India): `dayLabel()` formats with the machine's locale and returns
"Sat, 3 Oct, 2026", which the test's `/3 Oct 2026|Oct 3, 2026/` does not accept. It passes in CI (Linux). The test,
not the product, is locale-dependent.

## 4. Other test results (from the final submission)

Measured 30 Nov – 2 Dec 2026 on the commits named; not re-run on `782fad8`.

| Area | Result | Evidence |
|---|---|---|
| System testing | 53 black-box cases (EP, BVA, decision tables, state transitions, error guessing) and 30 acceptance cases, each tied to an automated test; all pass on `57d7906`, except that AT-03 (the CP2 full loop) is skipped in CI, see §1 | [document 07](../final-submission/5_07_System_Testing.md) |
| GUI testing | 55 GUI cases from the Vitest suite; 20 Playwright cases including axe accessibility | [document 08](../final-submission/5_08_GUI_Testing.md) |
| Mutation testing (code equal to `57d7906`) | Backend, mutmut: **73.9%** over 10 modules (695 of 941 tested mutants killed; `app/core/permissions.py` partial, 28 of 215 run). Frontend, Stryker: **79.67%** over 9 files (388 of 487) | [`mutation_testing.md`](evidence/mutation_testing.md), [document 09](../final-submission/5_09_Mutation_Testing.md) |
| Load (k6, local stack, rules-only, `9018402`) | NFR-24 messages p95 27 ms · NFR-25 result card p90 6.37 s · NFR-26 consequence report p90 3.32 s · NFR-32 live map delta p95 58 ms · `map_freshness.js` p95 0.94 s · 50 maps opening at once p95 1.24 s (was 16.0 s). **Fails:** snapshot under a reconnect storm, p95 5.59 s against NFR-02's 2 s | [`load/load_test_summary.md`](evidence/load/load_test_summary.md) |
| Live site (`9018402`) | Production smoke test 9 of 9 · TLS grade A+, TLS 1.2/1.3 only, HSTS not sent at the time of the scan · NFR-03 dashboard: warm median 475 ms (6/6 under 3 s), cold median 3.26 s (1/6 under 3 s) | [`production_smoke_test.txt`](evidence/production_smoke_test.txt), [`tls_scan_summary.md`](evidence/tls_scan_summary.md), [`nfr03_dashboard_timing.md`](evidence/nfr03_dashboard_timing.md) |
| AI accuracy (live model, measured 15–23 Nov) | Groq `openai/gpt-oss-120b`, hybrid candidates, benchmark v2: recall 73/82 = **0.89**, strict precision **0.75**; recall 1.00 for Conflicting, Ambiguous and Incomplete; Dependent held-out P/R/F1 0.43/0.75/0.55. Extraction 60/60; rule checks 16/16 rule-labelled reworded conflicts | [`eval/reports/accuracy_hybrid.md`](../../eval/reports/accuracy_hybrid.md) §6, [`final.md`](../../eval/reports/final.md) |

**Not done:** a manual WCAG 2.1 AA audit (only automated axe checks), the 30-suggestion correctness study (needs
human raters), per-story acceptance on the live site, usability-session numbers for US-22.

## 5. How to reproduce

```bash
# Backend, as CI runs it (PostgreSQL + pgvector and Redis running; see README "Running Tests")
cd backend && REQUIRE_DB=1 pytest --cov=app --cov-report=term-missing
# with branch coverage, as in §1
cd backend && REQUIRE_DB=1 pytest --cov=app --cov-branch --cov-report=term-missing

# Frontend
cd frontend && npm install && npx vitest run --coverage

# End-to-end (Compose stack up)
cd e2e && npx playwright test
```

The CI figures come from the run log: `gh run view 46966726048 --log`.

## 6. Evidence index

Summaries only; the raw outputs (k6 logs, mutant diffs, the Stryker HTML report, scan logs) stayed with the
submission package.

| File | What |
|---|---|
| `ci_test_results_main_782fad8.txt` | CI on `782fad8`: backend pytest with statement coverage, frontend Vitest, E2E, pip-audit, job list |
| `backend_test_coverage_main_782fad8.txt` | Local backend run with branch coverage on `782fad8` |
| `frontend_test_coverage_main_782fad8.txt` | Local Vitest run with v8 coverage on `782fad8` |
| `ci_test_results_main_6e73ffc.txt` | CI on `6e73ffc`, the code snapshot of the submission |
| `mutation_testing.md` | mutmut and Stryker method, scores, survivors and equivalent mutants |
| `load/load_test_summary.md` | k6 re-run on `9018402` compared with `load/reports/cp2.md` |
| `production_smoke_test.txt`, `nfr03_dashboard_timing.md` | Live-site smoke test and NFR-03 dashboard timing |
| `tls_scan_summary.md` | TLS scan of the live site (testssl.sh 3.2) |
