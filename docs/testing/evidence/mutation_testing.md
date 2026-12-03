# Mutation testing: backend (mutmut) and frontend (Stryker), 30 Nov – 1 Dec 2026

All numbers below were measured. The raw files are in `evidence/mutation/`:

* `backend_results_worker{1,2,3}.txt`: the per-module result lines.
* `survivors_<module>.diff`: every surviving backend mutant.
* `frontend_stryker_report.html`: the full Stryker report. Open it in a browser to see each mutant.
* `run_backend_mutation.sh` and `stryker.frontend.json`: the exact scripts and configuration used.

## 1. What code and which tests

* **Code under test.** The production modules are identical to `main` at `57d7906` (the snapshot in
  `repo/`), with one exception: `app/srs/fidelity.py` is the later version from PR #132 (`a7771d6`,
  merged to `main` on 30 Nov). None of the nine frontend files differs from `57d7906`.
* **Tests used.** The full test suite of the coverage branch `test/parth-coverage-final`, which is not
  merged to `main`. That branch adds the edge-case and boundary tests written to reach 100% coverage
  (see `docs/engineering/test-plan.md` §8). Some test files named below, such as
  `tests/services/test_lifecycle_edges.py`, are therefore **not** in `repo/`.
* **Tools.** mutmut 2.5.1 inside the backend Docker image (Python 3.11, real Postgres + pgvector and
  Redis), and Stryker 8.7.1 with the Vitest runner.

## 2. Method

**Backend (mutmut).** mutmut generates one mutant per change to the source:
* an operator swapped (`==` to `!=`, `or` to `and`, `+` to `-`);
* a number changed by one;
* a string wrapped in `XX…XX`, or a value replaced by `None`;
* `break` and `continue` swapped;
* a decorator removed.

It then runs the selected tests against each mutant. A mutant is **killed** if any test fails and
**survives** if every test passes. **Score = (killed + suspicious + timeout) / mutants tested.**
"Suspicious" means the tests passed but ran much slower than normal; mutmut counts it as killed.

To keep each run accurate, tests were chosen per module as follows:

1. One full run of the suite recorded **per-test coverage contexts**: for every line, which test ran it.
2. For each module, the test files that execute at least one of its lines were reduced by a greedy
   set cover. This keeps the smallest set of files that still executes every line any test executes.
   The module's own test files (`tests/**/test_<module>*.py`) are always added. Every mutated line is
   therefore run by at least one selected test.
3. mutmut ran with `pytest -x`, which stops a mutant at its first failing test.
4. mutmut edits source files in place, so it ran on a copy of the code. A pristine copy was restored
   before and after every module.

A first attempt on 30 Nov was **discarded**. A Docker crash had left two source files mutated, which
corrupted the results of the modules that followed. The script was then changed to restore the
pristine copy every time, and every module was re-run. Three Docker workers ran in parallel.

**Frontend (Stryker).** Stryker ran the Vitest suite (609 tests) with `coverageAnalysis: "perTest"`, so
each mutant runs only the tests that cover it. It reports to HTML and JSON and saves progress in
incremental mode. Nine files of pure logic and data hooks were mutated. The baseline run took 7 min
21 s; the whole run took 176 minutes.

Commands:

```bash
# backend, inside the backend image, with /work/backend = copy of the code and /work/pristine/app
MODULES="app/consequences/risk.py ..." sh /work/run_backend_mutation.sh
# per module the script runs:
mutmut run --paths-to-mutate <module> --runner "python -m pytest -x -q -p no:cacheprovider <selected tests>" --tests-dir tests

# frontend, in frontend/
npx stryker run stryker.frontend.json
```

## 3. Backend results (mutmut)

| Module | Test files selected | Mutants | Killed | Survived | Not tested | Score |
|---|---|---|---|---|---|---|
| `app/consequences/risk.py` | `consequences/test_risk_boundaries.py`, `consequences/test_risk_severity.py` | 52 | 45 | 7 | 0 | **86.5%** |
| `app/consequences/delta.py` | `consequences/test_consequences.py`, `consequences/test_delta_branches.py`, `graph/test_deltas.py` | 89 | 77 | 12 | 0 | **86.5%** |
| `app/ingestion/segmentation/rules.py` | `ingestion/test_segmenter.py`, `ingestion/test_segmenter_edges.py` | 36 | 31 | 5 | 0 | **86.1%** |
| `app/core/security.py` | `api/test_auth.py`, `core/test_security.py`, `security/test_injection.py`, `test_isolation.py`, `test_join_codes.py`, `test_merge_rules.py`, `test_rate_limits.py` | 84 | 68 | 16 | 0 | **81.0%** |
| `app/services/decision_rules.py` | `api/test_decision_rules.py`, `services/test_decision_rules_edges.py` | 190 | 148 | 42 | 0 | **77.9%** |
| `app/lint/engine.py` | `api/test_authoring_aids.py`, `lint/test_engine.py`, `lint/test_engine_boundaries.py` | 56 | 43 (1 suspicious) | 13 | 0 | **76.8%** |
| `app/classification/prompting.py` | `api/test_authoring_aids.py`, `classification/test_detection.py`, `test_prompting.py`, `test_pure_edges.py` | 76 | 56 | 20 | 0 | **73.7%** |
| `app/srs/fidelity.py` | `api/test_srs.py`, `srs/test_srs_inputs_checks.py` | 119 | 81 | 35 | 3 | **69.8%** |
| `app/services/lifecycle.py` | `api/test_lifecycle.py`, `services/test_lifecycle_edges.py` | 132 | 80 | 47 | 5 | **63.0%** |
| `app/services/agreement.py` | `api/test_decision_rules.py`, `api/test_review_merge.py`, `services/test_small_service_edges.py` | 115 | 66 | 49 | 0 | **57.4%** |
| **10 modules, total** | | **949** | **695** | **246** | **8** | **73.9%** |
| `app/core/permissions.py` (**partial**) | `api/test_permissions.py`, `core/test_permissions_catalogue.py`, `core/test_permissions_self_check.py`, `permissions/test_matrix.py` | 215 | 9 of 28 tested | 19 | 187 | 32.1% of the 28 tested; **not a module score** |

Notes on the table:

* **Not tested.** Each module had a 4-hour limit. Eight mutants in `lifecycle.py` and `fidelity.py`
  were not reached and are left out of those two scores.
* **`permissions.py` was stopped by decision.** Its tests check every permission against every role on
  Postgres, so each mutant took about 10 minutes, roughly 36 hours for the whole module. Only 28 of
  215 mutants ran, so the 32.1% describes those 28 and is not a module score.
* **Earlier result for comparison.** An earlier run (28 Nov, `main` at `eea5be7`, using only each
  module's own test file) scored `lint/engine.py` 60.7% and `consequences/risk.py` 51.4%. The
  boundary tests written against its survivors raised these to 76.8% and 86.5%.

### 3.1 What the 246 surviving mutants are

| Kind | Count | Meaning |
|---|---|---|
| Type alias, default or decorator | 22 | e.g. `Literal["low", …]` to `Literal["XXlowXX", …]`, `@dataclass(frozen=True)` to `frozen=False`, `@cache` removed. Almost all are **equivalent**: runtime behaviour does not change, so no test can kill them |
| String literal changed | 131 | Error and log messages, reason texts, labels. These mostly mean the exact wording is not asserted. Some are regular expressions wrapped in `XX…XX`, which *do* change behaviour (see below) |
| Logic or value changed | 93 | Comparisons, `or`↔`and`, constants ±1, defaults to `None`/`""`. **These are real test gaps**, apart from a few equivalent cases |

Examples taken from `evidence/mutation/survivors_*.diff`:

```diff
# app/consequences/risk.py: equivalent (a type alias is not used at runtime)
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = Literal["XXlowXX", "medium", "high"]

# app/consequences/risk.py: real gap (the high-severity filter is not checked at its edge)
-    severe = [e for e in delta.get("still_open", []) if e.get("severity") == "high"]
+    severe = [e for e in delta.get("still_open", []) if e.get("severity") != "high"]

# app/services/lifecycle.py: real gap (no test uses a reason exactly 3 characters long)
-MIN_REASON = 3
+MIN_REASON = 4

# app/srs/fidelity.py: real gap (no test text is exactly 25 characters long)
-MIN_FOREIGN_TEXT = 25  # shorter texts ("Log in.") would match by accident
+MIN_FOREIGN_TEXT = 26

# app/services/agreement.py: real gap (the fallback label is not asserted)
-        label = requirement.source_req_id or "The requirement"
+        label = requirement.source_req_id and "The requirement"

# app/core/security.py: equivalent (both sides use the same constant, so a token still round-trips)
-JWT_AUDIENCE = "rcd-api"
+JWT_AUDIENCE = "XXrcd-apiXX"

# app/lint/engine.py: equivalent (removing the cache only changes speed)
-@cache

# app/ingestion/segmentation/rules.py: changes behaviour (the anchored pattern can no longer match)
-TOC_LINE_PATTERN = re.compile(r"(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$")
+TOC_LINE_PATTERN = re.compile(r"XX(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$XX")
```

The last example changes behaviour but survives, so no selected test depends on this pattern
matching a table-of-contents line. The pattern needs a direct test.

### 3.2 Equivalent mutants (cannot be killed)

* Edits to `Literal[...]` type aliases, or a type alias replaced by `None`.
* `@dataclass(frozen=True)` to `frozen=False` where nothing mutates the instance.
* `@cache` or `@lru_cache` removed: only speed changes.
* JWT issuer, audience and token-type constants that are both written and checked from the same
  constant.
* Probably equivalent, not proven: defensive guards marked `# pragma: no cover`, such as
  `if requirement is None or project is None` mutated to `and`. No test reaches these guards.

Excluding the 22 typing and decorator mutants alone raises the 10-module score from 73.9% to
**75.7%** (695 of 919).

## 4. Frontend results (Stryker)

| File | Mutants | Killed | Survived | Timeout / no coverage / errors | Score |
|---|---|---|---|---|---|
| `features/channels/mentions.ts` | 48 | 44 | 4 | 0 | **91.67%** |
| `features/composer/ears.ts` | 47 | 41 | 6 | 0 | **87.23%** |
| `features/composer/authoring.ts` | 86 | 74 | 12 | 0 | **86.05%** |
| `features/map/history.ts` | 62 | 53 | 9 | 0 | **85.48%** |
| `features/members/decisionRules.ts` | 53 | 45 | 8 | 0 | **84.91%** |
| `app/usePermissions.ts` | 39 | 28 | 11 | 0 | **71.79%** |
| `features/findings/suggestions.ts` | 49 | 34 | 15 | 0 | **69.39%** |
| `features/analytics/changes.ts` | 97 | 65 | 32 | 0 | **67.01%** |
| `features/channels/runs.ts` | 6 | 4 | 2 | 0 | **66.67%** |
| **All 9 files** | **487** | **388** | **99** | **0** | **79.67%** |

**What survived.** 72 of the 99 survivors are string, array or object literals. Most are TanStack
Query cache keys (`queryKey: ["graph-revisions", projectId]` to `[]` or `""`) and the query-string
parameter names they send. Tests render one query at a time, so a wrong key is not noticed. A wrong
key could still serve stale data in the real app, so the keys need direct tests.

Other real gaps:

* `composer/authoring.ts`, line 52: `score >= 50` to `score > 50` survives. The "fair" band is not
  tested at exactly 50.
* `channels/mentions.ts`, line 32: removing the longest-name-first sort survives. No test has a
  mention name that is a prefix of another.
* `composer/ears.ts`, line 10: weakening the regular expression `/^the\s+/i` survives. No test has
  "the" in the middle of a system name.
* `findings/suggestions.ts`, lines 71–72: the polling `refetchInterval` can be removed. The 3-second
  polling while a suggestion is pending is not tested.

**Static mutants.** Stryker found 55 static mutants (11%), which mutate values computed once at module
load. They were run in full rather than skipped with `ignoreStatic`.

## 5. Not done

| Item | Status |
|---|---|
| `app/core/permissions.py` in full | Stopped after 28 of 215 mutants (about 10 minutes per mutant, about 36 hours in total). Partial cache kept |
| 8 mutants in `lifecycle.py` and `fidelity.py` | Not reached within the 4-hour limit per module |
| Tests to kill the backend run's survivors | Not written yet. The gaps above (boundary values 3, 25 and 50; label fallbacks; message texts; query keys) are the plan |
| A re-run after those tests | Not done |
| Other backend modules and frontend components (`.tsx`) | Not mutated. Only the 11 backend modules and 9 frontend logic files above were chosen |
| Merging the tests used here into `main` | The coverage branch `test/parth-coverage-final` is not merged |
