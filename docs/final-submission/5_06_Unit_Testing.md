> Converted from the final-submission document `5_06_Unit_Testing.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**Unit Testing**

Test approach (pytest, Vitest), white-box testing with worked examples from our tests, and measured code coverage

| **Field** | **Value** |
|---|---|
| Document | 06 — Unit Testing |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | evidence/backend_test_coverage.txt, evidence/frontend_test_coverage.txt, docs/engineering/test-plan.md, backend/tests, frontend/tests on main @ 57d7906 (29 Nov 2026) |

## 1. Summary

| **Suite** | **Tool** | **Size on** `main` | **Result (30 Nov 2026)** | **Coverage** |
|---|---|---|---|---|
| Backend unit + integration | pytest ≥ 8.2 + pytest-cov, against real PostgreSQL 16 + pgvector and Redis 7 | 135 test files, 1,514 test functions (3,795 cases after parametrisation) | **3,759 passed, 0 failed, 36 skipped** | **93%** statements and branches combined (16,208 statements, 3,302 branches) |
| Frontend unit + component | Vitest 2.1.9 + React Testing Library + jsdom, v8 coverage | 28 test files, 209 tests | **209 passed** | **78.68%** statements, **77.94%** branches, 69.87% functions, 78.68% lines |
| Backend after the snapshot | pytest | `9018402`: 3,805 tests · `6e73ffc` (CI): 4,789 tests | **all passed** | `9018402`: 92% statements + branches · `6e73ffc`: **99% statements** (CI, no branches) (§6.1) |
| Frontend after the snapshot | Vitest | `9018402`: 622 tests · `6e73ffc` (CI): 660 tests | **all passed** | `9018402`: **99.64%** statements, **99.14%** branches; `6e73ffc`: not collected (§6.1) |

**Coverage is not 100%.** The professor asks for 100% statement and branch coverage. At the snapshot `57d7906` the backend is at 93% and the frontend at 78.68% / 77.94% (§5). The coverage work by Affan and Abhyudit merged on 2 Dec, after the snapshot: the frontend reached **99.64% / 99.14%** on `9018402`, and the backend **99% of statements** on `6e73ffc` (CI, statements only). Neither is 100% (§6).

## 2. How We Test

### 2.1 Levels and tools

| **Level** | **Tool** | **What it checks** | **Where** |
|---|---|---|---|
| Unit (pure logic) | pytest, marked `pytestmark = pytest.mark.unit` | Parsers, segmentation rules, lint engine, risk rules, permission catalogue, token handling, narrator sentences | `backend/tests/ingestion`, `lint`, `consequences`, `core`, `graph` |
| Service / integration | pytest with a real database per test (transaction rolled back), Redis, `FakeTransport` for the LLM, `HashingEmbedder` for vectors | Services, Celery task bodies called directly, SQL constraints and triggers | `backend/tests/services`, `classification`, `embeddings`, `search`, `db` |
| API | pytest + FastAPI `TestClient` | Every endpoint: success, 401, **403** for a missing permission, **404** for another workspace, 422 validation | `backend/tests/api` (47 files), `tests/permissions/test_matrix.py` |
| Real-time | pytest + WebSocket test client, in-memory fan-out | Handshake, subscriptions, tenant isolation, revocation | backend/tests/realtime |
| Frontend unit / component | Vitest + React Testing Library; `fetch` and the socket mocked | Pure functions (`applyDelta`, `wordDiff`, EARS preview, lint) and components rendered with providers | frontend/tests/*.test.ts(x) |

**Rules our tests follow** (from `AGENTS.md` and the coverage brief):

- No sleeps, no real network and no real LLM calls. LLM transports and SDK modules are replaced with fakes.
- Tests assert behaviour, not just executed lines: each branch is driven and its outcome checked.
- Every new endpoint gets a 404 test for another workspace and a 403 test for a missing permission (Definition of Done, test plan §5).
- `ruff`, `ruff format` and `mypy` must be clean, and module docstrings name the story and requirement IDs.

### 2.2 Running the suites

```
# backend (inside the backend image, Postgres + Redis running)
REQUIRE_DB=1 python -m pytest --cov=app --cov-branch --cov-report=term
# one module, with missing lines
python -m pytest tests/consequences --cov=app.consequences.risk --cov-branch --cov-report=term-missing
```

```
# frontend
cd frontend && npx vitest run --coverage
npx vitest run tests/map.test.tsx --coverage --coverage.include=src/features/map/**
```

CI (`.github/workflows/backend-ci.yml`, `frontend-ci.yml`) runs both suites on every push and pull request. The latest run on `main` (#130, 29 Nov 2026) passed (`evidence/ci_runs_main.txt`).

### 2.3 Test doubles

| **Double** | **Replaces** | **Why** |
|---|---|---|
| `FakeTransport` (`app/classification/llm_client.py`) | Gemini / Groq HTTP calls | Scripted replies, including invalid JSON and failures, to drive the retry and fallback branches |
| `HashingEmbedder` (`app/embeddings/model.py`) | SentenceTransformer model | Deterministic vectors without downloading a model |
| `CountingBudget`, `UnlimitedBudget` | RedisBudget | Make "budget exhausted" reproducible |
| `InProcessEventBus`, `MemoryFanout` | Redis pub/sub | Assert exactly which events were published |
| `InMemorySessionStore`, `InMemoryRateLimiter` | Redis session store and limiter | Clocked stores to test the grace window and replay (`tests/services/test_sessions.py`) |
| tests/factories.py | — | Builds users, workspaces, memberships, projects and requirements with valid defaults |

## 3. White-Box Testing

White-box tests are designed from the code's control flow. For each unit we draw the control-flow graph (CFG), compute the **cyclomatic complexity** V(G) = decisions + 1, which is the number of independent (basis) paths, and check that every path has a test. We report statement and branch coverage, and we used mutation testing (document 09) to find boundary values the branch tests missed.

### 3.1 Example 1 — lint quality score (`app/lint/engine.py: score_of`)

```
WEIGHTS = {"error": 25, "warning": 10, "info": 3}
```

```
def score_of(issues: list[LintIssue]) -> tuple[int, Quality]:
    score = max(0, 100 - sum(WEIGHTS[issue.severity] for issue in issues))   # D1: max() floor
    quality: Quality = "good" if score >= 80 else "fair" if score >= 50 else "poor"  # D2, D3
    return score, quality
```


Figure 1: Control-flow graph of score_of — V(G) = 3 decisions + 1 = 4 basis paths

| **Basis path** | **Input (from the test)** | **Expected** | **Test (**`backend/tests/lint/test_engine.py`**)** |
|---|---|---|---|
| P1: no floor, ≥ 80 | `score_of([])` and a clean EARS sentence | (100, "good") | `test_score_bands`, `test_the_score_and_quality_follow_the_published_weights` |
| P2: no floor, 50–79 | "The page shall load quickly, be user-friendly and robust." (3 warnings) | (70, "fair") | test_score_bands |
| P3: no floor, < 50 | "It shall be fast, easy, robust and TBD." | score = max(0, 100 − Σ), `"poor"` | test_the_score_and_quality_follow_the_published_weights |
| P4: floor reached | Issues weighing more than 100 | (0, "poor") | Added after the snapshot (written on the coverage branch; on `main` at `6e73ffc`): `tests/lint/test_engine_boundaries.py` |

These tests give 100% branch coverage of `score_of`, yet mutation testing showed that `score >= 80` → `score > 80` and `>= 50` → `> 50` **survived**: no test used a score of exactly 80 or 50. So branch coverage alone was not enough. The boundary tests added on `test/parth-coverage-final` (`test_engine_boundaries.py`: band edges 80 and 50, info weight 3, floor at 0) check those values; document 09 has the details.

### 3.2 Example 2 — change-request risk level (`app/consequences/risk.py: assess`)

```
def assess(checks, impact, delta) -> tuple[RiskLevel, list[str]]:
    high, medium = [], []
    for check in checks:                                   # D1 loop
        if check.key == "stale":                           # D2
            continue
        if check.status == "fail":                         # D3
            high.append(check.message)
        elif check.status == "warning":                    # D4
            (high if check.key == "protected" else medium).append(check.message)   # D5
    count = len(impact.affected)
    if count > MANY_AFFECTED:                              # D6 (10)
        high.append(f"{count} requirements are affected")
    elif count >= SOME_AFFECTED:                           # D7 (3)
        medium.append(f"{count} requirements are affected")
    severe = [e for e in delta.get("still_open", []) if e.get("severity") == "high"]
    if severe:                                             # D8 (US-08, Sprint 6)
        medium.append(f"{len(severe)} High-severity finding(s) stay open")
    if delta.get("new"):                                   # D9
        medium.append(...)
    if high:                                               # D10
        return "high", high + medium
    if medium:                                             # D11
        return "medium", medium
    return "low", ["No check raised a concern"]
```

V(G) = 11 decisions + 1 = **12** basis paths (the filter inside the list comprehension is counted with D8). The table shows the test inputs that drive each decision both ways.

| **Decision** | **True case → expected** | **False case → expected** | **Test** |
|---|---|---|---|
| D2 stale | A failing `stale` check is ignored → level from the other checks | Other keys evaluated | `test_risk_boundaries.py` (stale check ignored even when failing) |
| D3 fail | New conflict with REQ-040 → `high`, reason "The new text conflicts with REQ-040" | — | `tests/consequences/test_consequences.py` (report with `risk_level == "high"`, line 217) |
| D4/D5 warning | `protected` warning → `high`; other warnings → `medium` | `ok` / `not_run` → no risk | `test_a_protected_requirement_is_high_risk`; dependency warning → `medium` (line 245) |
| D6 > 10 affected | 11 affected → `high` | 10 → not high | `test_risk_boundaries.py` (counts 2 / 3 / 10 / 11) |
| D7 ≥ 3 affected | 3 → `medium` | 2 → `low` | test_risk_boundaries.py |
| D8 High severity left open | one High-severity finding in `still_open` → `medium` | the finding resolved by the change → not a risk | `tests/consequences/test_risk_severity.py::test_a_high_severity_finding_left_open_raises_the_risk_to_medium`, `::test_resolving_a_high_severity_finding_is_not_a_risk` |
| D9 new findings | 1 new → "1 new finding with the new text"; 2 → "2 new findings" | none → no reason | `test_risk_boundaries.py` (singular/plural) |
| D10/D11 | `high` returns high + medium reasons in order | `low` returns "No check raised a concern" | `test_risk_boundaries.py` (reason ordering) |

Before the boundary tests, 18 of the 37 mutants of `risk.py` survived (51.4%). They were boundary mutants such as `count > 10` → `count >= 10` and `SOME_AFFECTED = 3` → `4`, plus the exact reason strings. The tests named `test_risk_boundaries.py` are not in the `57d7906` snapshot: they were written on the coverage branch, used by the mutation run (document 09), and reached `main` after the snapshot (they are in the `6e73ffc` tree). The D8 tests are on `main` (Sprint 6, US-08).

### 3.3 Example 3 — refresh-token rotation (`app/services/sessions.py: refresh_session`)

| **Branch** | **Condition** | **Test input** | **Expected** | **Test** |
|---|---|---|---|---|
| B1 | No cookie | `cookie=None` or empty | 401 `session_expired`, cookie cleared | tests/api/test_auth_refresh.py::test_no_usable_cookie_is_401_and_clears_it |
| B2 | Token does not decode | An access token sent as refresh | 401 | test_an_access_token_is_not_a_refresh_token |
| B3 | Use.FIRST | First use | New pair; old cookie rotated | test_the_cookie_buys_a_working_access_token_and_is_rotated |
| B4 | Use.WITHIN_GRACE | Two tabs refresh at once | Both succeed | `test_two_tabs_refreshing_together_both_succeed`; `tests/services/test_sessions.py::test_first_use_then_grace_then_replay` |
| B5 | Use.REPLAYED | Re-use after the grace window | Whole session revoked, 401 | `test_a_replayed_token_revokes_the_whole_session`; `test_a_replay_revokes_every_token_of_the_session` |
| B6 | Use.REVOKED | Sibling token of a revoked session | 401 | test_a_replay_revokes_every_token_of_the_session |
| B7 | User missing or inactive | Account deactivated after sign-in | Session revoked, 401 | test_a_deactivated_account_cannot_refresh |
| B8 | Store unavailable | Redis down | 503, fails closed | `test_redis_down_fails_closed`, `test_a_redis_outage_is_a_503_not_a_crash` |

The clocked store test drives the time-based branch exactly at its edges. It advances the fake clock by exactly `REUSE_GRACE_SECONDS` (still `WITHIN_GRACE`), then by one more second (`REPLAYED`).

### 3.4 Example 4 — permission check with protected-only grants (`AccessContext.can`)

```
def can(self, permission: str, *, protected_requirement: bool = False) -> bool:
    if permission not in self.permissions:                                # C1
        return False
    return protected_requirement or permission not in self.protected_only  # C2 ∨ C3
```

| **Case** | **C1 held** | **C2 protected** | **C3 not protected-only** | **Result** | **Test** |
|---|---|---|---|---|---|
| 1 | no | – | – | False | tests/permissions/test_matrix.py::test_route_is_allowed_exactly_for_holders_of_its_permission |
| 2 | yes | False | True (ordinary grant) | True | same matrix test (every permission × 9 roles) |
| 3 | yes | False | False (Compliance `finding.review`) | False | tests/api/test_finding_review.py::test_a_compliance_reviewer_cannot_act_on_an_ordinary_finding |
| 4 | yes | True | False | True | test_only_a_compliance_reviewer_acts_on_a_protected_requirements_finding |

This gives **MC/DC**-style coverage: each condition is shown to change the outcome independently.

### 3.5 Example 5 (frontend) — applying a live-map delta (`src/features/map/api.ts: applyDelta`)

```
export function applyDelta(snapshot, delta) {
  if (delta.from_revision !== snapshot.revision) return null;      // D1: gap → re-fetch
  for (const node of [...delta.added.nodes, ...delta.changed.nodes]) {
    const before = nodes.get(node.id);
    nodes.set(node.id, node.x === null && before ? { ...node, x: before.x, y: before.y } : node); // D2
  }
  ...  // removals, then revision = delta.to_revision
}
```

| **Path** | **Input** | **Expected** | **Test (**`frontend/tests/map.test.tsx`**)** |
|---|---|---|---|
| D1 true | Delta from revision 4 applied to snapshot revision 5 | null | "returns null for a gap so the map re-fetches" |
| D1 false, D2 true | Changed node without coordinates for a node already placed | Keeps the known x, y | "applies a delta that follows the snapshot and keeps known positions" |
| D2 false | New node with no position | Left unplaced for the layout | "leaves unplaced nodes without a position for the layout" |
| Batch | Deltas out of order and already included | Applied in revision order, duplicates skipped | "applies a batch in revision order and skips deltas already included" |
| Page level | A delta that does not follow the held revision | `MapPage` re-fetches the snapshot | "re-fetches the snapshot when a delta does not follow the revision held" |

`applyDelta` is fully covered; `useGraphDeltas.ts` is at 98.87% (line 91 uncovered).

## 4. Black-Box Techniques Used in Unit and API Tests

These techniques are applied inside the same suites; the full black-box test cases are in document 07.

| **Technique** | **Example from our tests** |
|---|---|
| Boundary-value analysis | Upload exactly at the size limit is accepted, one byte over is 413 (`test_exactly_at_the_limit_is_accepted`, `test_one_byte_over_the_limit_is_413_and_nothing_is_kept`); sign-up: the 6th attempt per minute is 429 |
| Equivalence partitioning | Upload type: valid PDF, valid DOCX, renamed `.exe`, wrong magic bytes (`test_returns_400_with_a_specific_code_and_stores_nothing`, parametrised) |
| Decision table | Permission × default role for every route (`tests/permissions/test_matrix.py`) |
| State transition | Finding review actions from each status (`test_illegal_reviews_and_stale_findings_are_a_409`); requirement lifecycle (`test_illegal_moves_are_a_409`) |
| Error guessing | Forged `X-Forwarded-For` (`test_a_forged_forwarded_for_header_cannot_buy_a_fresh_budget`), HTML in messages stored as text, NUL in answers |

## 5. Code Coverage

### 5.1 Backend — measured result

Command: `REQUIRE_DB=1 python -m pytest --cov=app --cov-branch --cov-report=term` on `main` at `57d7906`, run 30 Nov 2026 in a clean test environment (Postgres + pgvector, Redis).

| **Metric** | **Value** |
|---|---|
| Statements | 16,208 (missed 882) |
| Branches | 3,302 (partially covered branch points: 438) |
| **Combined coverage** | **93%** |
| Modules measured | 240 |
| Modules at 100% | **104** |
| Tests | 3,759 passed, 0 failed, 36 skipped (13 min 21 s) |

**About the 36 skipped tests.** They need the `eval/benchmark_v2` files (planted SRS, below-threshold pairs), which were not mounted in the test container; for example `tests/integration/test_upload_extract.py`, `test_srs_fidelity.py`, `test_change_log.py` and `test_recall_layers.py` skip with "eval/benchmark_v2 is not reachable from this environment". CI on GitHub passes on `main`.

**Coverage by package** (statement coverage computed from the per-module Stmts/Miss columns; the combined percentage per module is in the appendix table):

| **Package** | **Modules** | **Statements** | **Missed** | **Statement coverage** | **Branches** | **Modules at 100%** |
|---|---|---|---|---|---|---|
| app (root) | 3 | 127 | 3 | 97.6% | 22 | 2 |
| app/api | 38 | 2385 | 70 | 97.1% | 202 | 9 |
| app/clarification | 7 | 262 | 29 | 88.9% | 70 | 5 |
| app/classification | 19 | 1538 | 166 | 89.2% | 344 | 5 |
| app/consequences | 7 | 494 | 34 | 93.1% | 132 | 3 |
| app/context | 4 | 408 | 14 | 96.6% | 126 | 2 |
| app/core | 12 | 775 | 83 | 89.3% | 116 | 7 |
| app/embeddings | 7 | 271 | 40 | 85.2% | 60 | 1 |
| app/export | 6 | 314 | 18 | 94.3% | 126 | 1 |
| app/graph | 11 | 820 | 29 | 96.5% | 186 | 4 |
| app/ingestion | 12 | 710 | 35 | 95.1% | 226 | 7 |
| app/intake | 9 | 632 | 20 | 96.8% | 152 | 2 |
| app/lint | 3 | 169 | 2 | 98.8% | 12 | 1 |
| app/models | 31 | 1178 | 2 | 99.8% | 2 | 29 |
| app/notifications | 5 | 224 | 18 | 92.0% | 34 | 2 |
| app/realtime | 4 | 348 | 22 | 93.7% | 68 | 2 |
| app/schemas | 14 | 629 | 2 | 99.7% | 20 | 12 |
| app/search | 5 | 464 | 16 | 96.6% | 126 | 1 |
| app/services | 31 | 3580 | 180 | 95.0% | 1038 | 6 |
| app/srs | 8 | 579 | 78 | 86.5% | 178 | 1 |
| app/suggestions | 4 | 301 | 21 | 93.0% | 62 | 2 |
| **Total** | 240 | 16208 | 882 | 94.6% | 3302 | 104 |

### 5.2 Backend modules already at 100%

| **#** | **Module** | **#** | **Module** | **#** | **Module** |
|---|---|---|---|---|---|
| 1 | __init__.py | 2 | api/__init__.py | 3 | api/analysis_runs.py |
| 4 | api/auth.py | 5 | api/deps.py | 6 | api/drafts.py |
| 7 | api/me.py | 8 | api/messages.py | 9 | api/reports.py |
| 10 | api/router.py | 11 | clarification/__init__.py | 12 | clarification/delivery.py |
| 13 | clarification/impact_analysis.py | 14 | clarification/question_gen.py | 15 | clarification/schemas.py |
| 16 | classification/__init__.py | 17 | classification/change_summary.py | 18 | classification/classifier.py |
| 19 | classification/schemas.py | 20 | classification/wording.py | 21 | consequences/__init__.py |
| 22 | consequences/impact.py | 23 | consequences/schemas.py | 24 | context/__init__.py |
| 25 | context/brief.py | 26 | core/__init__.py | 27 | core/auth.py |
| 28 | core/config.py | 29 | core/database.py | 30 | core/errors.py |
| 31 | core/rate_limit.py | 32 | core/security.py | 33 | embeddings/__init__.py |
| 34 | export/__init__.py | 35 | graph/__init__.py | 36 | graph/api.py |
| 37 | graph/revisions.py | 38 | graph/schemas.py | 39 | ingestion/__init__.py |
| 40 | ingestion/errors.py | 41 | ingestion/parsers/__init__.py | 42 | ingestion/parsers/base.py |
| 43 | ingestion/parsers/pdf_parser.py | 44 | ingestion/segmentation/__init__.py | 45 | ingestion/segmentation/rules.py |
| 46 | intake/__init__.py | 47 | intake/ears.py | 48 | lint/__init__.py |
| 49 | main.py | 50 | models/__init__.py | 51 | models/analysis.py |
| 52 | models/attributes.py | 53 | models/audit.py | 54 | models/base.py |
| 55 | models/baseline.py | 56 | models/change_request.py | 57 | models/change_review.py |
| 58 | models/channel.py | 59 | models/consequence.py | 60 | models/context.py |
| 61 | models/decision_rule.py | 62 | models/document.py | 63 | models/draft.py |
| 64 | models/embedding.py | 65 | models/enums.py | 66 | models/graph.py |
| 67 | models/issue.py | 68 | models/join_code.py | 69 | models/membership.py |
| 70 | models/notification.py | 71 | models/ownership.py | 72 | models/project.py |
| 73 | models/requirement.py | 74 | models/review.py | 75 | models/social.py |
| 76 | models/srs.py | 77 | models/suggestion.py | 78 | models/workspace.py |
| 79 | notifications/__init__.py | 80 | notifications/api.py | 81 | realtime/__init__.py |
| 82 | realtime/events.py | 83 | schemas/__init__.py | 84 | schemas/auth.py |
| 85 | schemas/channels.py | 86 | schemas/common.py | 87 | schemas/context.py |
| 88 | schemas/documents.py | 89 | schemas/findings.py | 90 | schemas/join_codes.py |
| 91 | schemas/messages.py | 92 | schemas/permissions.py | 93 | schemas/projects.py |
| 94 | schemas/workspaces.py | 95 | search/__init__.py | 96 | services/__init__.py |
| 97 | services/access.py | 98 | services/requirements.py | 99 | services/signup.py |
| 100 | services/upload_validation.py | 101 | services/workspaces.py | 102 | srs/__init__.py |
| 103 | suggestions/__init__.py | 104 | suggestions/schemas.py |  |  |

### 5.3 Lowest-covered backend modules and what is uncovered

The evidence run used `--cov-report=term`, which gives percentages but no missing line numbers. The descriptions below come from what each module contains and from test plan §8.

| **Module** | **Cover** | **What the uncovered code is** | **Plan** |
|---|---|---|---|
| app/srs/tasks.py | 0% | Celery entry points `generate_task` and `regenerate_task` (US-61). Tests record the enqueue and call `generator.generate()` directly, never the task wrapper. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/core/tasks.py | 32% | Celery task wrappers (`run_document_task`, `after_run`, resume jobs). Tests call the service functions directly, not the wrappers. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/embeddings/tasks.py | 35% | Celery entry points for embedding. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/classification/llm_client.py | 53% | Real SDK transports (`GeminiTransport`, `GroqTransport`, `AnthropicTransport`), which tests never call because they use `FakeTransport`. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/embeddings/model.py | 69% | `SentenceTransformerEmbedder` (model loading); tests use `HashingEmbedder`. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/classification/tasks.py | 70% | Retry and failure branches of the classification tasks. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/srs/service.py | 78% | `regenerate()` runs only inside the `suggestions.srs_regenerate` task, which the API test enqueues but does not run; some conflict branches of `publish()` (label clash) need concurrent sessions. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/suggestions/tasks.py | 78% | Celery wrapper of suggestion generation. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/notifications/hooks.py | 79% | Hooks for notification kinds that no API test triggers. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |
| app/clarification/tasks.py | 81% | Retry, budget and failure branches of the clarification task. | Executed on the closed coverage branch (§6.2); #150 covers it on `main` after the snapshot (§6.1) |

Most of the remaining gaps in modules between 80% and 99% are **error and race branches**: a queue or Redis outage, a lost row lock, or a concurrent update. Driving them needs fault injection, for example a failing broker or a second session.

### 5.4 Frontend — measured result

Command: `npx vitest run --coverage` (v8) on `main` at `57d7906`, run 30 Nov 2026: 28 files, 209 tests passed.

| **Metric** | **Value** |
|---|---|
| Statements | 78.68% (9,224 of 11,722) |
| Branches | 77.94% (2,103 of 2,698) |
| Functions | 69.87% (705 of 1,009) |
| Lines | 78.68% |

**Per folder and file** (from `evidence/frontend_test_coverage.txt`):

| **File** | **% Stmts** | **% Branch** | **% Funcs** | **% Lines** | **Uncovered lines** |
|---|---|---|---|---|---|
| **All files** | 78.68 | 77.94 | 69.87 | 78.68 |  |
| **src** | 0 | 0 | 0 | 0 |  |
| types.ts | 0 | 0 | 0 | 0 |  |
| **src/api** | 66.31 | 91.37 | 84.61 | 66.31 |  |
| client.ts | 78.84 | 91.22 | 90.9 | 78.84 | 108-109,139-173 |
| download.ts | 3.22 | 100 | 0 | 3.22 | 7-36 |
| types.ts | 0 | 0 | 0 | 0 |  |
| **src/app** | 62.46 | 71.15 | 73.8 | 62.46 |  |
| App.tsx | 0 | 0 | 0 | 0 | 1-35 |
| AppShell.tsx | 11.88 | 100 | 0 | 11.88 | 22-28,33-136 |
| ComingSoon.tsx | 0 | 0 | 0 | 0 | 1-9 |
| auth.tsx | 89.88 | 90 | 100 | 89.88 | ...89,132,145-146 |
| queryClient.ts | 0 | 0 | 0 | 0 | 1-19 |
| routes.tsx | 83.65 | 65.38 | 75 | 83.65 | 64-73,77-84 |
| socket.ts | 70.42 | 68.88 | 81.48 | 70.42 | ...34,343,350-360 |
| ...ermissions.ts | 100 | 82.35 | 100 | 100 | 19,34,39 |
| **src/components** | 97.83 | 89.65 | 94.44 | 97.83 |  |
| Badge.tsx | 100 | 100 | 100 | 100 |  |
| Button.tsx | 100 | 100 | 100 | 100 |  |
| Drawer.tsx | 92.95 | 88.23 | 100 | 92.95 | 40-43,49 |
| SourceBadge.tsx | 100 | 75 | 100 | 100 | 15 |
| Tabs.tsx | 97.91 | 75 | 100 | 97.91 | 29 |
| Toast.tsx | 100 | 83.33 | 66.66 | 100 | 43,63 |
| WordDiff.tsx | 100 | 100 | 100 | 100 |  |
| **...ures/analytics** | 90.49 | 77.58 | 75 | 90.49 |  |
| ChangesPanel.tsx | 87.42 | 80 | 60 | 87.42 | ...74-177,206,209 |
| changes.ts | 100 | 72.22 | 100 | 100 | 84,88-89,106-107 |
| **src/features/auth** | 98.53 | 84.44 | 100 | 98.53 |  |
| AuthLayout.tsx | 100 | 100 | 100 | 100 |  |
| LoginPage.tsx | 97.1 | 60 | 100 | 97.1 | 40-42 |
| ...hCodePage.tsx | 98.49 | 85.71 | 100 | 98.49 | 50-51 |
| **...ures/baselines** | 97.76 | 75.51 | 73.68 | 97.76 |  |
| BaselineList.tsx | 99.06 | 88.88 | 54.54 | 99.06 | 27 |
| CompareView.tsx | 93.87 | 54.54 | 100 | 93.87 | 26,39,54 |
| api.ts | 100 | 100 | 100 | 100 |  |
| **...atures/changes** | 83.45 | 78.74 | 70.9 | 83.45 |  |
| ChangeEditor.tsx | 89.96 | 73.56 | 57.14 | 89.96 | ...94,218,310-312 |
| ...questList.tsx | 16.21 | 100 | 0 | 16.21 | 22-90 |
| ...questPage.tsx | 85.97 | 74.5 | 71.42 | 85.97 | ...,89-91,122-140 |
| ChecksTab.tsx | 95.51 | 74.41 | 85.71 | 95.51 | 83,92,104-108 |
| DiffView.tsx | 77.55 | 76.08 | 80 | 77.55 | 61-97,106,123 |
| MergeBox.tsx | 69.23 | 84.9 | 50 | 69.23 | ...60-161,172-209 |
| ReviewsTab.tsx | 92.02 | 78.18 | 66.66 | 92.02 | ...97-102,225-230 |
| api.ts | 98.55 | 100 | 84.21 | 98.55 | 311,341 |
| **...tures/channels** | 83.46 | 73.07 | 65.38 | 83.46 |  |
| ChannelList.tsx | 73.07 | 70 | 25 | 73.07 | ...,68-83,102-104 |
| ChannelView.tsx | 77.46 | 71.87 | 60 | 77.46 | 46-52,74-84 |
| Composer.tsx | 85.91 | 73.17 | 75 | 85.91 | ...58-160,163-165 |
| MessageItem.tsx | 79.76 | 77.41 | 50 | 79.76 | 71-84,86,108-109 |
| MessageList.tsx | 62.85 | 52.94 | 50 | 62.85 | 63-65,68-80,84-95 |
| ResultCard.tsx | 93.75 | 67.5 | 83.33 | 93.75 | ...11-114,135,144 |
| Thread.tsx | 100 | 93.33 | 50 | 100 | 22 |
| api.ts | 88.61 | 77.77 | 73.33 | 88.61 | ...00-201,205-207 |
| mentions.ts | 100 | 70 | 100 | 100 | 13-16 |
| runs.ts | 100 | 100 | 100 | 100 |  |
| **...res/compliance** | 92.82 | 61.53 | 70 | 92.82 |  |
| ...anceQueue.tsx | 89.78 | 62.5 | 50 | 89.78 | ...81,114,142,144 |
| ...ctedBadge.tsx | 100 | 75 | 100 | 100 | 16 |
| ...onControl.tsx | 98.14 | 47.36 | 71.42 | 98.14 | 59 |
| api.ts | 94.73 | 100 | 83.33 | 94.73 | 94-95 |
| **...tures/composer** | 93.75 | 78.35 | 76.81 | 93.75 |  |
| ...ringPanel.tsx | 99.47 | 66.03 | 88.88 | 99.47 | 121 |
| ComposerPage.tsx | 88.73 | 79.26 | 48 | 88.73 | ...45,377-379,396 |
| ...atePicker.tsx | 100 | 100 | 50 | 100 |  |
| PreviewPane.tsx | 100 | 88.88 | 100 | 100 | 42 |
| SlotFields.tsx | 78.26 | 75 | 66.66 | 78.26 | 23,35-43 |
| api.ts | 100 | 91.89 | 100 | 100 | 109,116-117 |
| authoring.ts | 97.18 | 71.42 | 100 | 97.18 | 63-64 |
| ears.ts | 100 | 84.61 | 100 | 100 | 8,29 |
| **...ures/dashboard** | 96.44 | 85.71 | 84 | 96.44 |  |
| ...boardPage.tsx | 99.33 | 85.1 | 86.36 | 99.33 | 32 |
| api.ts | 72.22 | 100 | 66.66 | 72.22 | 67-71 |
| **...res/discussion** | 87.26 | 75.58 | 77.55 | 87.26 |  |
| ...sionPanel.tsx | 98.36 | 68.51 | 73.91 | 98.36 | 112-114,153 |
| VoteTally.tsx | 0 | 0 | 0 | 0 | 1-43 |
| WatchButton.tsx | 100 | 100 | 66.66 | 100 |  |
| api.ts | 87.64 | 86.36 | 86.36 | 87.64 | ...13,156,158-161 |
| **...tures/feedback** | 98.95 | 78.72 | 92.3 | 98.95 |  |
| ...dbackPage.tsx | 98.77 | 76.47 | 85.71 | 98.77 | 46,94 |
| api.ts | 100 | 84.61 | 100 | 100 | 66 |
| **...tures/findings** | 92.53 | 85.16 | 82.35 | 92.53 |  |
| FindingCard.tsx | 100 | 84.61 | 100 | 100 | 15,30 |
| ...ingDrawer.tsx | 88.97 | 76.92 | 87.5 | 88.97 | ...52-154,157-164 |
| FindingsPage.tsx | 88.23 | 83.33 | 50 | 88.23 | 64-66,114-124 |
| ...rityBadge.tsx | 100 | 100 | 100 | 100 |  |
| ...tyControl.tsx | 100 | 88.23 | 75 | 100 | 19,26 |
| ...tionPanel.tsx | 87.27 | 80 | 70.58 | 87.27 | ...48-151,165-176 |
| api.ts | 100 | 100 | 100 | 100 |  |
| suggestions.ts | 100 | 100 | 100 | 100 |  |
| **...eatures/issues** | 96.83 | 81.04 | 80.59 | 96.83 |  |
| IssueList.tsx | 91.04 | 72.72 | 55 | 91.04 | ...38-148,160-165 |
| IssuePage.tsx | 100 | 85.18 | 83.33 | 100 | ...05,141,175,207 |
| ...ernDialog.tsx | 100 | 73.33 | 90 | 100 | 35-40,53,66-72,78 |
| api.ts | 100 | 96 | 100 | 100 | 70 |
| **src/features/kit** | 3.84 | 100 | 0 | 3.84 |  |
| KitPage.tsx | 3.84 | 100 | 0 | 3.84 | 11-68 |
| **src/features/map** | 63.2 | 72.94 | 53.44 | 63.2 |  |
| ChangesFeed.tsx | 100 | 100 | 66.66 | 100 |  |
| GraphCanvas.tsx | 38.87 | 56.25 | 66.66 | 38.87 | ...20-175,226-390 |
| Legend.tsx | 100 | 100 | 100 | 100 |  |
| MapPage.tsx | 88.84 | 61.81 | 17.64 | 88.84 | ...97-199,263-266 |
| NodeDrawer.tsx | 12.66 | 20 | 50 | 12.66 | 51-202 |
| PreviewLayer.tsx | 44.7 | 42.85 | 25 | 44.7 | 62-88,94-120 |
| TableView.tsx | 100 | 47.05 | 50 | 100 | 22,49-55,74-79 |
| TimeSlider.tsx | 100 | 100 | 100 | 100 |  |
| api.ts | 70.17 | 100 | 77.77 | 70.17 | 92-95,143-155 |
| history.ts | 78.87 | 91.66 | 60 | 78.87 | 109-115,118-125 |
| ...raphDeltas.ts | 98.87 | 90 | 100 | 98.87 | 91 |
| **...atures/members** | 77.19 | 75.21 | 63.41 | 77.19 |  |
| ...sionOwner.tsx | 100 | 100 | 100 | 100 |  |
| ...nRulesTab.tsx | 78.16 | 81.81 | 20 | 78.16 | ...44-150,170-172 |
| JoinCodesTab.tsx | 88.83 | 70 | 53.84 | 88.83 | ...05,228-231,240 |
| JoinPage.tsx | 27.58 | 16.66 | 33.33 | 27.58 | 27-48,51-74 |
| ...questsTab.tsx | 92.85 | 75 | 83.33 | 92.85 | 12-15,35-36 |
| MembersPage.tsx | 8.69 | 100 | 0 | 8.69 | 13-35 |
| MembersTab.tsx | 62.57 | 84 | 38.46 | 62.57 | ...52-157,168-230 |
| ...tSettings.tsx | 85.82 | 72.72 | 73.33 | 85.82 | 166-185 |
| RoleEditor.tsx | 95.91 | 62.16 | 87.5 | 95.91 | 70,118-120 |
| RolesTab.tsx | 90.76 | 78.94 | 66.66 | 90.76 | 64-69 |
| ...aceCreate.tsx | 4.76 | 100 | 0 | 4.76 | 11-57 |
| api.ts | 83.76 | 96.96 | 80 | 83.76 | ...48-253,257-266 |
| decisionRules.ts | 97.43 | 68.75 | 63.63 | 97.43 | 81 |
| **.../notifications** | 100 | 86.48 | 80 | 100 |  |
| Bell.tsx | 100 | 85.71 | 100 | 100 | 17 |
| Inbox.tsx | 100 | 84.21 | 57.14 | 100 | 47,50-51 |
| api.ts | 100 | 90.9 | 100 | 100 | 41 |
| **...tures/projects** | 51.02 | 77.41 | 56 | 51.02 |  |
| ...tHomePage.tsx | 3.57 | 100 | 0 | 3.57 | 15-80 |
| ...tSwitcher.tsx | 3.84 | 100 | 0 | 3.84 | 11-69 |
| UploadDialog.tsx | 88.97 | 64.28 | 37.5 | 88.97 | 31-36,44-50,55-56 |
| ...eHomePage.tsx | 5.71 | 100 | 0 | 5.71 | 8-45 |
| api.ts | 75 | 88.23 | 78.57 | 75 | 64-72,82-87,94-95 |
| **...res/prototypes** | 21.98 | 100 | 15.38 | 21.98 |  |
| ...Prototype.tsx | 63.52 | 100 | 0 | 63.52 | 62-93 |
| MapSpike.tsx | 11.22 | 100 | 33.33 | 11.22 | 40-52,57-234 |
| Prototypes.tsx | 9.89 | 100 | 0 | 9.89 | ...48-179,189-210 |
| routes.tsx | 100 | 100 | 100 | 100 |  |
| **...s/requirements** | 96.42 | 79.1 | 71.73 | 96.42 |  |
| OwnerChip.tsx | 100 | 66.66 | 100 | 100 | 10 |
| ...estDialog.tsx | 97.87 | 82.6 | 75 | 97.87 | 53,125 |
| ...mentsPage.tsx | 91.66 | 91.66 | 33.33 | 91.66 | 43-45 |
| ...entsTable.tsx | 95.79 | 73.8 | 42.85 | 95.79 | ...64-167,292-293 |
| Timeline.tsx | 94.44 | 72 | 83.33 | 94.44 | 86,88,90,92,94 |
| ...onHistory.tsx | 100 | 81.25 | 100 | 100 | 19-21 |
| api.ts | 100 | 92.3 | 100 | 100 | 55 |
| **...eatures/review** | 90.97 | 80.95 | 66.66 | 90.97 |  |
| ...ewActions.tsx | 90.97 | 80.95 | 66.66 | 90.97 | 141-153 |
| **...features/setup** | 31.57 | 69.56 | 50 | 31.57 |  |
| ...reatePage.tsx | 3.38 | 100 | 0 | 3.38 | 11-74 |
| SetupBanner.tsx | 79.41 | 80 | 50 | 79.41 | 40-47 |
| SetupWizard.tsx | 31.52 | 64.28 | 60 | 31.52 | ...02-104,110-249 |
| ...ceActions.tsx | 13.33 | 100 | 0 | 13.33 | 7-24 |
| api.ts | 41.93 | 75 | 60 | 41.93 | 84-94,97-103 |
| **src/features/srs** | 84.71 | 76.86 | 48.48 | 84.71 |  |
| ...dedBanner.tsx | 82.35 | 93.33 | 25 | 82.35 | 34-42 |
| ...inessCard.tsx | 85.05 | 94.44 | 37.5 | 85.05 | 36-42,52-54,93-95 |
| ...ionReview.tsx | 89.36 | 69.44 | 50 | 89.36 | 82,84-87,94-101 |
| SrsPage.tsx | 80.83 | 65.9 | 28.57 | 80.83 | ...31-133,179-196 |
| api.ts | 88.23 | 85.71 | 65.38 | 88.23 | ...34-136,165-167 |

**Frontend files at 100% statements and 100% branches (16):** `components/Badge.tsx`, `components/Button.tsx`, `components/WordDiff.tsx`, `features/auth/AuthLayout.tsx`, `features/baselines/api.ts`, `features/channels/runs.ts`, `features/composer/EarsTemplatePicker.tsx`, `features/discussion/WatchButton.tsx`, `features/findings/SeverityBadge.tsx`, `features/findings/api.ts`, `features/findings/suggestions.ts`, `features/map/ChangesFeed.tsx`, `features/map/Legend.tsx`, `features/map/TimeSlider.tsx`, `features/members/DecisionOwner.tsx`, `features/prototypes/routes.tsx`. Another 23 are at 100% statements with a few branches left, e.g. `FindingCard.tsx`, `SeverityControl.tsx`, `IssuePage.tsx`, `VersionHistory.tsx`, the notifications files and `requirements/api.ts`.

**What is uncovered in the frontend:**

- **Developer-only pages** count against the total on `main`: `MapSpike.tsx` (11%, Sprint 0 spike), `Prototypes.tsx` (10%, US-22 prototypes) and `KitPage.tsx` (4%, component kit; exercised only by the Playwright smoke test). Test plan §8 says they are meant to be excluded, but on `main` the coverage settings in `frontend/vite.config.ts` exclude only `src/main.tsx`, so the 78.68% includes them.
- **Files with little or no component test yet:** `App.tsx`, `ComingSoon.tsx`, `queryClient.ts` and `types.ts` (0%), `download.ts` (3%), `AppShell.tsx` (12%), `ChangeRequestList.tsx` (16%) and `PreviewLayer.tsx` (45%). Several Sprint 6 screens are partly covered: `SrsPage.tsx` 81% statements / 66% branches, `Timeline.tsx` 94% / 72%.
- **Canvas code:** `GraphCanvas.tsx` (39%) and `NodeDrawer.tsx` (13%) drive Cytoscape.js, which jsdom cannot lay out. They are exercised end-to-end by Playwright instead.
- **Error branches** in `socket.ts` (70%) and `api/client.ts` (79%).

## 6. Coverage Work Toward 100%

The coverage work was done by **Affan (frontend) and Abhyudit (backend)**, testing, and closed on 2 Dec 2026. It followed the shared coverage brief: tests only, no application changes, and unreachable code reported rather than excluded. It reached `main` **after** the `57d7906` snapshot, in two PRs:

| **PR** | **Author** | **Merged (2 Dec 2026, UTC)** | **What** |
|---|---|---|---|
| #145 | Affan (`Affan689`) | 03:13 | Frontend coverage tests for app, changes, findings, map, members and dashboard |
| #150 | Abhyudit (`abhyudits`) | 13:48 | Backend: "raise coverage to 100% of reachable code" |

An earlier combined branch, `test/parth-coverage-final` (PR #133), was closed without merging; the mutation tests of document 09 come from it.

So the official figures for the snapshot remain those of §5. The measurements below were taken on later commits and are reported with the commit they belong to (`evidence/`, files named by commit).

### 6.1 Coverage measured after the snapshot

| **Commit** | **What** | **Backend** | **Frontend** | **Source** |
|---|---|---|---|---|
| `57d7906` (snapshot, 29 Nov) | Local run with branches (§5) | 3,759 passed, 36 skipped; **93%** statements + branches (16,208 statements, 882 missed; 3,302 branches, 438 partial) | 209 passed; **78.68%** statements, 77.94% branches | `backend_test_coverage_main_57d7906.txt`, `frontend_test_coverage_main_57d7906.txt` |
| `9018402` (#138, 2 Dec 07:35 UTC; after #145, before #150) | Local run with branches | 3,805 passed, 36 skipped, 0 failed (11 min 19 s); **92%** statements + branches (16,576 statements, 940 missed; 3,414 branches, 450 partial); 102 of 241 modules at 100% | 622 passed in 56 files; **99.64%** statements, **99.14%** branches, 99.46% functions, 99.64% lines | `backend_test_coverage_main_9018402.txt`, `frontend_test_coverage_main_9018402.txt` |
| `6e73ffc` (#141, 2 Dec 14:01 UTC; after #150) | GitHub Actions run 46897852398 | 4,789 passed, 0 failed (5 min 29 s); **99% statements** (17,544 statements, 117 missed in 14 modules). **CI measures statements only** | 660 passed in 61 files; **CI collects no frontend coverage** | ci_test_results_main_6e73ffc.txt |

**Reading the three rows.**

- **Frontend:** #145 raised frontend coverage from 78.68% / 77.94% to **99.64% / 99.14%** (measured on `9018402`).
- **Backend:** at `9018402` it was still 92%, because #150 had not merged; the code had also grown (16,576 statements against 16,208). After #150, CI reports **99% of statements** on `6e73ffc`.
- **Not 100%.** No commit reaches 100%. Backend branch coverage after #150, and frontend coverage after `9018402`, were not measured.

**Backend statements still missed on 6e73ffc** (117 in 14 modules, from the CI log):

| **Module** | **Missed** | **Cover** |
|---|---|---|
| app/core/tasks.py | 42 | 74% |
| app/services/analysis_orchestrator.py | 25 | 93% |
| app/classification/tasks.py | 18 | 94% |
| app/graph/snapshot_cache.py | 7 | 91% |
| app/core/mail.py | 5 | 90% |
| `app/classification/preflight.py`, `app/graph/api.py`, `app/services/change_requests.py`, `app/services/processing.py`, `app/services/registration.py` | 3 each | 94–98% |
| app/consequences/checks.py | 2 | 99% |
| `app/api/documents.py`, `app/core/database.py`, `app/services/membership.py` | 1 each | 98–99% |

`core/tasks.py`, `analysis_orchestrator.py` and `classification/tasks.py` hold most of what is left: Celery wrappers and recovery paths. `snapshot_cache.py`, `mail.py` and `registration.py` are new after the snapshot (#138, #147).

### 6.2 The closed coverage branch (`test/parth-coverage-final`, PR #133)

| **Item** | **Value** |
|---|---|
| Command | `python -m pytest -q -p no:cacheprovider --cov=app --cov-context=test` (first step of `run_backend_mutation.sh`, 30 Nov 2026) |
| Tests on the branch | 202 test files, 2,059 test functions |
| Result | **4,471 passed, 0 failed, 36 skipped** in 26 min 6 s |
| Statements executed | **16,248 of 16,248** in 221 modules with code: **100% statement coverage** (derived, see below) |
| Branch coverage | Not recorded (line data only) |

**How the 100% was derived.** The run saved a coverage.py database (`.coverage.contexts`, in the team's `results.zip`) but no report. We counted statements with a script that applies coverage.py's rules: statements from the syntax tree; decorators as separate statements; docstrings, `...` and `global`/`nonlocal` lines not counted; `# pragma: no cover` and `if TYPE_CHECKING:` blocks excluded. Checked against the official report of `57d7906`, it gives the same count for 234 of 240 modules (16,220 against 16,208 in total). The database has an executed line for every counted statement except 9, all in the 6 modules the script over-counts. The branch was closed; its work reached `main` through #145 and #150.

### 6.3 Plan to reach 100%

| **#** | **Action** | **Owner** |
|---|---|---|
| 1 | Measure branch coverage on `main` after #150 (`--cov-branch`) and frontend coverage after `9018402`; add `--cov-branch` to CI | Abhyudit, Affan |
| 2 | Cover the 117 statements left on `6e73ffc`, mostly Celery wrappers and recovery paths (call the tasks with fake brokers and clocks) | Abhyudit |
| 3 | List unreachable code with reasons instead of excluding it, as the coverage brief requires | Abhyudit, Affan |

## Appendix A — Backend Coverage per Module

From `evidence/backend_test_coverage.txt` (Stmts, Miss, Branch, BrPart, combined Cover).

| **Module** | **Stmts** | **Miss** | **Branch** | **BrPart** | **Cover** |
|---|---|---|---|---|---|
| app/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/api/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/api/ai_feedback.py | 60 | 1 | 2 | 1 | 97% |
| app/api/analysis_runs.py | 39 | 0 | 0 | 0 | 100% |
| app/api/analytics.py | 25 | 1 | 2 | 1 | 93% |
| app/api/auth.py | 75 | 0 | 4 | 0 | 100% |
| app/api/baselines.py | 88 | 2 | 4 | 2 | 96% |
| app/api/change_requests.py | 220 | 4 | 14 | 4 | 97% |
| app/api/change_summary.py | 42 | 2 | 6 | 1 | 94% |
| app/api/channels.py | 57 | 1 | 2 | 1 | 97% |
| app/api/clarifications.py | 78 | 3 | 20 | 4 | 93% |
| app/api/compliance.py | 101 | 2 | 6 | 2 | 96% |
| app/api/concerns.py | 33 | 1 | 2 | 1 | 94% |
| app/api/consequences.py | 86 | 2 | 8 | 3 | 95% |
| app/api/context.py | 49 | 2 | 8 | 2 | 93% |
| app/api/decision_rules.py | 137 | 6 | 14 | 6 | 92% |
| app/api/deps.py | 15 | 0 | 0 | 0 | 100% |
| app/api/documents.py | 38 | 2 | 6 | 2 | 91% |
| app/api/drafts.py | 35 | 0 | 0 | 0 | 100% |
| app/api/exports.py | 56 | 2 | 6 | 2 | 94% |
| app/api/findings.py | 32 | 1 | 2 | 1 | 94% |
| app/api/health.py | 33 | 6 | 0 | 0 | 82% |
| app/api/intake.py | 45 | 1 | 2 | 1 | 96% |
| app/api/issues.py | 111 | 2 | 4 | 2 | 97% |
| app/api/join_codes.py | 63 | 5 | 6 | 2 | 90% |
| app/api/me.py | 22 | 0 | 6 | 0 | 100% |
| app/api/messages.py | 47 | 0 | 0 | 0 | 100% |
| app/api/projects.py | 53 | 4 | 8 | 4 | 87% |
| app/api/reports.py | 2 | 0 | 0 | 0 | 100% |
| app/api/requirements.py | 93 | 1 | 12 | 2 | 97% |
| app/api/requirements_compose.py | 22 | 1 | 2 | 1 | 92% |
| app/api/roles.py | 39 | 1 | 2 | 1 | 95% |
| app/api/router.py | 18 | 0 | 2 | 0 | 100% |
| app/api/severity.py | 28 | 1 | 4 | 1 | 94% |
| app/api/social.py | 183 | 2 | 10 | 2 | 98% |
| app/api/srs.py | 199 | 6 | 16 | 4 | 94% |
| app/api/suggestions.py | 67 | 5 | 14 | 5 | 88% |
| app/api/timeline.py | 37 | 1 | 2 | 1 | 95% |
| app/api/workspaces.py | 57 | 2 | 6 | 2 | 94% |
| app/clarification/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/clarification/delivery.py | 8 | 0 | 2 | 0 | 100% |
| app/clarification/generator.py | 102 | 5 | 28 | 3 | 94% |
| app/clarification/impact_analysis.py | 0 | 0 | 0 | 0 | 100% |
| app/clarification/question_gen.py | 0 | 0 | 0 | 0 | 100% |
| app/clarification/schemas.py | 7 | 0 | 0 | 0 | 100% |
| app/clarification/tasks.py | 145 | 24 | 40 | 10 | 81% |
| app/classification/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/classification/attributes.py | 154 | 5 | 40 | 5 | 95% |
| app/classification/budget.py | 85 | 13 | 12 | 0 | 82% |
| app/classification/change_summary.py | 56 | 0 | 8 | 0 | 100% |
| app/classification/classifier.py | 21 | 0 | 0 | 0 | 100% |
| app/classification/context_pack.py | 67 | 6 | 20 | 4 | 84% |
| app/classification/explain.py | 55 | 3 | 20 | 4 | 91% |
| app/classification/feedback_loop.py | 94 | 2 | 24 | 3 | 96% |
| app/classification/llm_client.py | 187 | 78 | 36 | 6 | 53% |
| app/classification/narrative.py | 88 | 2 | 22 | 0 | 98% |
| app/classification/preflight.py | 76 | 6 | 8 | 2 | 90% |
| app/classification/prompting.py | 62 | 1 | 14 | 2 | 96% |
| app/classification/result_card.py | 114 | 3 | 42 | 3 | 96% |
| app/classification/schemas.py | 43 | 0 | 8 | 0 | 100% |
| app/classification/severity.py | 65 | 2 | 22 | 3 | 94% |
| app/classification/srs_sections.py | 65 | 2 | 8 | 0 | 97% |
| app/classification/suggest.py | 94 | 4 | 24 | 2 | 95% |
| app/classification/tasks.py | 138 | 39 | 24 | 6 | 70% |
| app/classification/wording.py | 74 | 0 | 12 | 0 | 100% |
| app/cli.py | 89 | 3 | 22 | 3 | 95% |
| app/consequences/__init__.py | 2 | 0 | 0 | 0 | 100% |
| app/consequences/checks.py | 154 | 20 | 42 | 4 | 86% |
| app/consequences/delta.py | 69 | 6 | 34 | 5 | 89% |
| app/consequences/impact.py | 65 | 0 | 10 | 0 | 100% |
| app/consequences/risk.py | 31 | 1 | 20 | 1 | 96% |
| app/consequences/schemas.py | 87 | 0 | 8 | 0 | 100% |
| app/consequences/tasks.py | 86 | 7 | 18 | 2 | 91% |
| app/context/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/context/brief.py | 78 | 0 | 8 | 0 | 100% |
| app/context/drafter.py | 174 | 5 | 64 | 6 | 95% |
| app/context/service.py | 156 | 9 | 54 | 10 | 91% |
| app/core/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/core/auth.py | 71 | 0 | 12 | 0 | 100% |
| app/core/celery_app.py | 11 | 1 | 0 | 0 | 91% |
| app/core/config.py | 105 | 0 | 20 | 0 | 100% |
| app/core/database.py | 24 | 0 | 0 | 0 | 100% |
| app/core/errors.py | 99 | 0 | 6 | 0 | 100% |
| app/core/logging.py | 33 | 4 | 4 | 0 | 84% |
| app/core/middleware.py | 84 | 0 | 26 | 1 | 99% |
| app/core/permissions.py | 65 | 3 | 22 | 3 | 93% |
| app/core/rate_limit.py | 89 | 0 | 8 | 0 | 100% |
| app/core/security.py | 81 | 0 | 6 | 0 | 100% |
| app/core/tasks.py | 113 | 75 | 12 | 0 | 32% |
| app/embeddings/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/embeddings/candidates.py | 73 | 2 | 22 | 3 | 95% |
| app/embeddings/contract.py | 26 | 4 | 0 | 0 | 85% |
| app/embeddings/incremental.py | 41 | 3 | 12 | 2 | 91% |
| app/embeddings/model.py | 46 | 13 | 8 | 0 | 69% |
| app/embeddings/store.py | 64 | 5 | 16 | 2 | 91% |
| app/embeddings/tasks.py | 21 | 13 | 2 | 0 | 35% |
| app/export/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/export/markdown.py | 81 | 7 | 34 | 4 | 90% |
| app/export/open_items.py | 108 | 6 | 34 | 5 | 92% |
| app/export/srs_docx.py | 30 | 2 | 18 | 1 | 90% |
| app/export/srs_pdf.py | 50 | 2 | 22 | 1 | 93% |
| app/export/template.py | 45 | 1 | 18 | 1 | 97% |
| app/graph/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/graph/api.py | 24 | 0 | 4 | 0 | 100% |
| app/graph/changelog.py | 122 | 2 | 34 | 3 | 97% |
| app/graph/changes_api.py | 155 | 4 | 18 | 5 | 95% |
| app/graph/deltas.py | 148 | 11 | 46 | 6 | 91% |
| app/graph/narrator.py | 89 | 2 | 28 | 2 | 97% |
| app/graph/positions.py | 48 | 3 | 14 | 2 | 92% |
| app/graph/preview.py | 77 | 6 | 18 | 6 | 87% |
| app/graph/revisions.py | 47 | 0 | 4 | 0 | 100% |
| app/graph/schemas.py | 56 | 0 | 0 | 0 | 100% |
| app/graph/service.py | 54 | 1 | 20 | 2 | 96% |
| app/ingestion/__init__.py | 4 | 0 | 0 | 0 | 100% |
| app/ingestion/errors.py | 1 | 0 | 0 | 0 | 100% |
| app/ingestion/models.py | 43 | 2 | 0 | 0 | 95% |
| app/ingestion/parsers/__init__.py | 3 | 0 | 0 | 0 | 100% |
| app/ingestion/parsers/base.py | 12 | 0 | 2 | 0 | 100% |
| app/ingestion/parsers/docx_parser.py | 61 | 0 | 26 | 3 | 97% |
| app/ingestion/parsers/pdf_layout.py | 210 | 28 | 80 | 7 | 84% |
| app/ingestion/parsers/pdf_parser.py | 56 | 0 | 12 | 0 | 100% |
| app/ingestion/pipeline.py | 32 | 0 | 8 | 1 | 98% |
| app/ingestion/segmentation/__init__.py | 2 | 0 | 0 | 0 | 100% |
| app/ingestion/segmentation/rules.py | 15 | 0 | 0 | 0 | 100% |
| app/ingestion/segmentation/segmenter.py | 271 | 5 | 98 | 4 | 98% |
| app/intake/__init__.py | 3 | 0 | 0 | 0 | 100% |
| app/intake/change_intake.py | 135 | 3 | 36 | 1 | 98% |
| app/intake/concerns.py | 63 | 6 | 10 | 2 | 89% |
| app/intake/drafts.py | 61 | 1 | 14 | 2 | 96% |
| app/intake/ears.py | 53 | 0 | 8 | 0 | 100% |
| app/intake/from_suggestion.py | 42 | 2 | 16 | 2 | 93% |
| app/intake/ownership.py | 98 | 2 | 30 | 4 | 95% |
| app/intake/posts.py | 89 | 5 | 26 | 4 | 92% |
| app/intake/schemas.py | 88 | 1 | 12 | 1 | 98% |
| app/lint/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/lint/api.py | 111 | 1 | 6 | 1 | 98% |
| app/lint/engine.py | 58 | 1 | 6 | 1 | 97% |
| app/main.py | 38 | 0 | 0 | 0 | 100% |
| app/models/__init__.py | 31 | 0 | 0 | 0 | 100% |
| app/models/analysis.py | 96 | 0 | 2 | 0 | 100% |
| app/models/attributes.py | 23 | 0 | 0 | 0 | 100% |
| app/models/audit.py | 18 | 0 | 0 | 0 | 100% |
| app/models/base.py | 16 | 0 | 0 | 0 | 100% |
| app/models/baseline.py | 22 | 0 | 0 | 0 | 100% |
| app/models/change_request.py | 54 | 0 | 0 | 0 | 100% |
| app/models/change_review.py | 34 | 0 | 0 | 0 | 100% |
| app/models/channel.py | 57 | 0 | 0 | 0 | 100% |
| app/models/consequence.py | 26 | 0 | 0 | 0 | 100% |
| app/models/context.py | 41 | 0 | 0 | 0 | 100% |
| app/models/decision_rule.py | 30 | 0 | 0 | 0 | 100% |
| app/models/document.py | 29 | 0 | 0 | 0 | 100% |
| app/models/draft.py | 12 | 0 | 0 | 0 | 100% |
| app/models/embedding.py | 15 | 0 | 0 | 0 | 100% |
| app/models/enums.py | 145 | 0 | 0 | 0 | 100% |
| app/models/graph.py | 48 | 0 | 0 | 0 | 100% |
| app/models/issue.py | 46 | 0 | 0 | 0 | 100% |
| app/models/join_code.py | 41 | 0 | 0 | 0 | 100% |
| app/models/membership.py | 32 | 0 | 0 | 0 | 100% |
| app/models/notification.py | 30 | 0 | 0 | 0 | 100% |
| app/models/ownership.py | 17 | 0 | 0 | 0 | 100% |
| app/models/project.py | 27 | 0 | 0 | 0 | 100% |
| app/models/requirement.py | 52 | 0 | 0 | 0 | 100% |
| app/models/review.py | 32 | 0 | 0 | 0 | 100% |
| app/models/role.py | 27 | 1 | 0 | 0 | 96% |
| app/models/social.py | 36 | 0 | 0 | 0 | 100% |
| app/models/srs.py | 50 | 0 | 0 | 0 | 100% |
| app/models/suggestion.py | 56 | 0 | 0 | 0 | 100% |
| app/models/user.py | 22 | 1 | 0 | 0 | 95% |
| app/models/workspace.py | 13 | 0 | 0 | 0 | 100% |
| app/notifications/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/notifications/api.py | 51 | 0 | 2 | 0 | 100% |
| app/notifications/hooks.py | 65 | 15 | 8 | 0 | 79% |
| app/notifications/service.py | 81 | 2 | 22 | 2 | 96% |
| app/notifications/subjects.py | 27 | 1 | 2 | 1 | 93% |
| app/realtime/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/realtime/bus.py | 71 | 6 | 6 | 2 | 90% |
| app/realtime/events.py | 65 | 0 | 0 | 0 | 100% |
| app/realtime/gateway.py | 212 | 16 | 62 | 7 | 91% |
| app/schemas/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/schemas/auth.py | 41 | 0 | 0 | 0 | 100% |
| app/schemas/channels.py | 49 | 0 | 6 | 0 | 100% |
| app/schemas/common.py | 15 | 0 | 0 | 0 | 100% |
| app/schemas/context.py | 58 | 0 | 0 | 0 | 100% |
| app/schemas/documents.py | 45 | 0 | 0 | 0 | 100% |
| app/schemas/findings.py | 108 | 0 | 0 | 0 | 100% |
| app/schemas/join_codes.py | 60 | 0 | 0 | 0 | 100% |
| app/schemas/messages.py | 38 | 0 | 0 | 0 | 100% |
| app/schemas/permissions.py | 9 | 0 | 0 | 0 | 100% |
| app/schemas/projects.py | 63 | 0 | 6 | 0 | 100% |
| app/schemas/requirements.py | 72 | 1 | 2 | 1 | 97% |
| app/schemas/roles.py | 25 | 1 | 4 | 1 | 93% |
| app/schemas/workspaces.py | 46 | 0 | 2 | 0 | 100% |
| app/search/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/search/relations.py | 130 | 0 | 40 | 1 | 99% |
| app/search/rule_checker.py | 204 | 14 | 80 | 10 | 92% |
| app/search/similar.py | 44 | 1 | 4 | 1 | 96% |
| app/search/thresholds.py | 86 | 1 | 2 | 1 | 98% |
| app/services/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/services/access.py | 80 | 0 | 20 | 0 | 100% |
| app/services/agreement.py | 70 | 4 | 28 | 1 | 93% |
| app/services/analysis_orchestrator.py | 215 | 27 | 58 | 11 | 86% |
| app/services/analytics.py | 71 | 5 | 20 | 5 | 89% |
| app/services/baselines.py | 74 | 1 | 8 | 1 | 98% |
| app/services/change_requests.py | 179 | 10 | 66 | 15 | 90% |
| app/services/channels.py | 143 | 8 | 34 | 7 | 92% |
| app/services/compliance.py | 165 | 9 | 48 | 12 | 90% |
| app/services/decision_rules.py | 188 | 7 | 52 | 5 | 95% |
| app/services/documents.py | 72 | 0 | 4 | 1 | 99% |
| app/services/findings.py | 97 | 12 | 36 | 5 | 86% |
| app/services/issues.py | 254 | 7 | 96 | 14 | 94% |
| app/services/join_codes.py | 188 | 8 | 54 | 10 | 93% |
| app/services/lifecycle.py | 101 | 5 | 40 | 5 | 93% |
| app/services/membership.py | 160 | 5 | 48 | 3 | 96% |
| app/services/messages.py | 216 | 11 | 70 | 11 | 92% |
| app/services/processing.py | 136 | 4 | 18 | 1 | 97% |
| app/services/projects.py | 66 | 1 | 14 | 1 | 98% |
| app/services/requirements.py | 22 | 0 | 10 | 0 | 100% |
| app/services/review_state.py | 120 | 5 | 52 | 6 | 94% |
| app/services/reviews.py | 140 | 9 | 64 | 6 | 91% |
| app/services/roles.py | 95 | 5 | 26 | 3 | 93% |
| app/services/sessions.py | 129 | 2 | 22 | 0 | 99% |
| app/services/signup.py | 58 | 0 | 8 | 0 | 100% |
| app/services/social.py | 167 | 12 | 38 | 9 | 90% |
| app/services/storage.py | 63 | 2 | 6 | 0 | 97% |
| app/services/timeline.py | 153 | 20 | 50 | 11 | 85% |
| app/services/upload_validation.py | 92 | 0 | 34 | 0 | 100% |
| app/services/users.py | 43 | 1 | 12 | 1 | 96% |
| app/services/workspaces.py | 23 | 0 | 2 | 0 | 100% |
| app/srs/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/srs/fidelity.py | 77 | 3 | 32 | 2 | 95% |
| app/srs/generator.py | 121 | 14 | 30 | 3 | 87% |
| app/srs/inputs.py | 55 | 5 | 10 | 3 | 85% |
| app/srs/outline.py | 96 | 6 | 42 | 5 | 92% |
| app/srs/readiness.py | 64 | 5 | 18 | 4 | 89% |
| app/srs/service.py | 149 | 28 | 46 | 11 | 78% |
| app/srs/tasks.py | 17 | 17 | 0 | 0 | 0% |
| app/suggestions/__init__.py | 0 | 0 | 0 | 0 | 100% |
| app/suggestions/schemas.py | 90 | 0 | 0 | 0 | 100% |
| app/suggestions/service.py | 179 | 14 | 54 | 12 | 88% |
| app/suggestions/tasks.py | 32 | 7 | 8 | 0 | 78% |
| **TOTAL** | **16208** | **882** | **3302** | **438** | **93%** |

## Appendix B — Frontend Test Inventory

| **Test file** | **Tests** | **Groups (describe blocks)** |
|---|---|---|
| frontend/tests/App.test.tsx | 1 | placeholder |
| frontend/tests/api-client.test.ts | 13 | apiFetch, silent re-login (US-19) |
| frontend/tests/auth.test.tsx | 9 | LoginPage, SignupWithCodePage, session restore and sign-out (US-19) |
| frontend/tests/authoring.test.tsx | 7 | lint in the browser (US-51, NFR-34), AuthoringPanel |
| frontend/tests/change-log.test.tsx | 8 | ChangesPanel, Timeline, TimeSlider, preview overlays |
| frontend/tests/change-requests.test.tsx | 17 | ChangeEditor, ChangeRequestPage, MergeBox, ChecksTab, DiffView, change_request events |
| frontend/tests/channels.test.tsx | 9 | mentions, ChannelList, ChannelView, realtime |
| frontend/tests/compliance.test.tsx | 12 | FindingCard severity and protection, SeverityControl, ProtectionControl, ComplianceQueue, AiFeedbackPage |
| frontend/tests/components.test.tsx | 8 | Drawer component, Tabs component, Toast component |
| frontend/tests/composer.test.tsx | 11 | the EARS preview mirrors the backend, ComposerPage |
| frontend/tests/discussion.test.tsx | 4 | DiscussionPanel, WatchButton |
| frontend/tests/findings.test.tsx | 5 | highlight, FindingsPage |
| frontend/tests/harness.test.tsx | 2 | test harness smoke test |
| frontend/tests/insights.test.tsx | 6 | DashboardPage (US-13), Baselines (US-40), Decision rules (US-57) |
| frontend/tests/issues.test.tsx | 10 | sourceOf, IssueList, IssuePage, RaiseConcernDialog |
| frontend/tests/map.test.tsx | 10 | applyDelta and applyAll, toElements, MapPage |
| frontend/tests/members-roles.test.tsx | 5 | describeRole, MembersTab, RolesTab |
| frontend/tests/members.test.tsx | 9 | JoinCodesTab, JoinPage, Setup wizard, map spike |
| frontend/tests/quote-offsets.test.ts | 1 | — |
| frontend/tests/requirements.test.tsx | 8 | RequirementsTable, RequirementsPage permissions, Tabs |
| frontend/tests/result-card.test.tsx | 8 | ResultCard, OwnershipRequestDialog |
| frontend/tests/review.test.tsx | 11 | ReviewActions, Clarification in the finding drawer, FindingsPage review filter |
| frontend/tests/root-redirect.test.tsx | 3 | RootRedirect with no workspace |
| frontend/tests/socket.test.ts | 10 | RealtimeConnection, applyEvent |
| frontend/tests/srs.test.tsx | 4 | SrsPage, BaselineList exports |
| frontend/tests/suggestions.test.tsx | 11 | SuggestionPanel (US-45), Change editor from an accepted suggestion (US-45, US-33), Inbox and bell (US-38), Thresholds (US-06) |
| frontend/tests/upload.test.tsx | 4 | UploadDialog, DocumentProgressList |
| frontend/tests/version-history.test.tsx | 3 | wordDiff, VersionHistory |

## Appendix — Diagram Sources (Mermaid)

Each figure above is generated from the Mermaid source below. Paste a source into any Mermaid renderer (e.g. GitHub Markdown, mermaid.live, `mmdc`) to edit and re-render it.

#### Figure 1: Control-flow graph of score_of — V(G) = 3 decisions + 1 = 4 basis paths

```mermaid
flowchart TD
  A["sum the weights<br/>score = 100 − Σ"] --> D1{"score below 0 ?"}
  D1 -- yes --> F0["score = 0"] --> D2
  D1 -- no --> D2{"score ≥ 80 ?"}
  D2 -- yes --> G["quality = good"]
  D2 -- no --> D3{"score ≥ 50 ?"}
  D3 -- yes --> FA["quality = fair"]
  D3 -- no --> P["quality = poor"]
  G --> R(["return"])
  FA --> R
  P --> R
```
