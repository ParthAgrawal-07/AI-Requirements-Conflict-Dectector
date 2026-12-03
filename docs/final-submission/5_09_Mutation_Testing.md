> Converted from the final-submission document `5_09_Mutation_Testing.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**Mutation Testing**

Method, backend (mutmut) and frontend (Stryker) scores per module, surviving and equivalent mutants, the partial permissions.py run and what was not done

| **Field** | **Value** |
|---|---|
| Document | 09 — Mutation Testing |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | evidence/mutation_testing.md and evidence/mutation/ (mutmut 2.5.1, Stryker 8.7.1, 30 Nov – 1 Dec 2026); docs/engineering/test-plan.md §8 |

## 1. Why Mutation Testing

Coverage (document 06) shows which lines and branches the tests **execute**. It does not show whether the tests would **notice** if the code were wrong. Mutation testing measures that. A tool makes many small faulty copies of the code, called mutants. For example, it changes `>=` to `>`, `3` to `4` or `continue` to `break`, empties a string, or removes a decorator. It then runs the tests against each copy. A mutant is:

- **killed** when at least one test fails, so the tests detect that fault;
- **survived** when every test still passes, which shows a test gap or an equivalent mutant;
- **equivalent** when the change cannot alter observable behaviour, so no test can ever kill it.

**Mutation score = (killed + suspicious + timeout) / mutants tested.** mutmut marks a mutant "suspicious" when the tests passed but ran much slower than normal, and counts it as killed.

## 2. Summary

| **Suite** | **Tool** | **Scope** | **Mutants tested** | **Killed** | **Survived** | **Score** |
|---|---|---|---|---|---|---|
| Backend | mutmut 2.5.1 | 10 modules | 941 (of 949; 8 not reached) | 695 | 246 | **73.9%** |
| Backend, typing and decorator mutants left out | — | same 10 modules | 919 | 695 | 224 | **75.7%** |
| Backend, `app/core/permissions.py` | mutmut 2.5.1 | **partial**: 28 of 215 mutants | 28 | 9 | 19 | 32.1% of the 28 tested; **not a module score** |
| Frontend | Stryker 8.7.1 (Vitest runner) | 9 files of logic and data hooks | 487 | 388 | 99 | **79.67%** |

**Which code and tests were used.** `evidence/mutation_testing.md` says the code was identical to `main` at `57d7906` except `app/srs/fidelity.py`, the later version from PR #132 (merged on 30 Nov, after the snapshot). The raw run folders (`results.zip`, `mutation/pristine/app`) show **seven** files that differ from `main`: `srs/fidelity.py`, `srs/generator.py`, `srs/service.py`, `api/srs.py`, `api/exports.py`, `services/compliance.py` and `classification/llm_client.py` (where `AnthropicTransport` is removed). Of these, only `fidelity.py` was mutated. The **tests** came from the coverage branch **test/parth-coverage-final (PR #133), which was closed without merging**; the coverage work later reached `main` through #145 and #150 (document 06 §6). That branch adds the edge-case and boundary tests written toward 100% coverage. Some test files named below, such as `tests/services/test_lifecycle_edges.py`, `tests/consequences/test_risk_boundaries.py` and `tests/lint/test_engine_boundaries.py`, are therefore **not** in the `57d7906` snapshot; they reached `main` later (all three are in the `6e73ffc` tree). Stryker likewise ran that branch's Vitest suite of 609 tests, against 209 tests on `main`.

## 3. Method

### 3.1 Backend (mutmut)

| **Item** | **Value** |
|---|---|
| Tool | **mutmut 2.5.1**, inside the backend Docker image (Python 3.11, real PostgreSQL + pgvector and Redis) |
| Dates | 30 Nov – 1 Dec 2026 |
| Operators | Operator swaps (`==`↔`!=`, `or`↔`and`, `+`↔`-`), numbers changed by one, strings wrapped in `XX…XX`, values replaced by `None`, `break`↔`continue`, decorators removed |
| Score | (killed + suspicious + timeout) / mutants tested |
| Time limit | 4 hours per module; three Docker workers in parallel |
| Script | evidence/mutation/run_backend_mutation.sh |

**How tests were chosen for each module** (so that every mutated line is run by at least one selected test):

- One full run of the suite recorded **per-test coverage contexts**, that is, which test ran each line.
- For each module, the test files that run at least one of its lines were reduced by a **greedy set cover** to the smallest set that still runs every line any test runs. The module's own test files (`tests/**/test_<module>*.py`) were always added.
- mutmut ran each mutant with `pytest -x`, which stops at the first failing test.
- mutmut edits source files in place, so it ran on a copy of the code. A pristine copy of `app/` was restored before and after every module.

**A first attempt was discarded.** On 30 Nov a Docker crash left two source files mutated, which corrupted the results of the modules that ran after it. The script was changed to restore the pristine copy every time, and every module was run again.

```
# backend, inside the backend image; /work/backend = copy of the code, /work/pristine/app = untouched copy
MODULES="app/consequences/risk.py ..." sh /work/run_backend_mutation.sh
# per module the script runs:
mutmut run --paths-to-mutate <module> \
  --runner "python -m pytest -x -q -p no:cacheprovider <selected tests>" --tests-dir tests
```

### 3.2 Frontend (Stryker)

| **Item** | **Value** |
|---|---|
| Tool | **Stryker 8.7.1** with the Vitest runner |
| Configuration | `evidence/mutation/stryker.frontend.json`: `coverageAnalysis: "perTest"` (each mutant runs only the tests that cover it), concurrency 2, 30 s timeout, incremental mode, HTML + JSON reports |
| Files mutated | 9 files of pure logic and data hooks (§5) |
| Duration | Baseline (dry) run 7 min 21 s; the whole run 176 minutes |
| Static mutants | 55 (11%), which mutate values computed once when the module loads. They were run in full rather than skipped with `ignoreStatic` |

```
# frontend, in frontend/
npx stryker run stryker.frontend.json
# report: evidence/mutation/frontend_stryker_report.html
```

## 4. Backend Results (mutmut)

| **Module** | **Test files selected** | **Mutants** | **Killed** | **Survived** | **Not tested** | **Score** |
|---|---|---|---|---|---|---|
| app/consequences/risk.py | `consequences/test_risk_boundaries.py`, `consequences/test_risk_severity.py` | 52 | 45 | 7 | 0 | **86.5%** |
| app/consequences/delta.py | `consequences/test_consequences.py`, `consequences/test_delta_branches.py`, `graph/test_deltas.py` | 89 | 77 | 12 | 0 | **86.5%** |
| app/ingestion/segmentation/rules.py | `ingestion/test_segmenter.py`, `ingestion/test_segmenter_edges.py` | 36 | 31 | 5 | 0 | **86.1%** |
| app/core/security.py | `api/test_auth.py`, `core/test_security.py`, `security/test_injection.py`, `test_isolation.py`, `test_join_codes.py`, `test_merge_rules.py`, `test_rate_limits.py` | 84 | 68 | 16 | 0 | **81.0%** |
| app/services/decision_rules.py | `api/test_decision_rules.py`, `services/test_decision_rules_edges.py` | 190 | 148 | 42 | 0 | **77.9%** |
| app/lint/engine.py | `api/test_authoring_aids.py`, `lint/test_engine.py`, `lint/test_engine_boundaries.py` | 56 | 43 (1 suspicious) | 13 | 0 | **76.8%** |
| app/classification/prompting.py | `api/test_authoring_aids.py`, `classification/test_detection.py`, `test_prompting.py`, `test_pure_edges.py` | 76 | 56 | 20 | 0 | **73.7%** |
| app/srs/fidelity.py | `api/test_srs.py`, `srs/test_srs_inputs_checks.py` | 119 | 81 | 35 | 3 | **69.8%** |
| app/services/lifecycle.py | `api/test_lifecycle.py`, `services/test_lifecycle_edges.py` | 132 | 80 | 47 | 5 | **63.0%** |
| app/services/agreement.py | `api/test_decision_rules.py`, `api/test_review_merge.py`, `services/test_small_service_edges.py` | 115 | 66 | 49 | 0 | **57.4%** |
| **10 modules, total** |  | **949** | **695** | **246** | **8** | **73.9%** |
| `app/core/permissions.py` (**partial**) | `api/test_permissions.py`, `core/test_permissions_catalogue.py`, `core/test_permissions_self_check.py`, `permissions/test_matrix.py` | 215 | 9 of 28 tested | 19 | 187 | 32.1% of the 28 tested; **not a module score** |

The test file paths are relative to `backend/tests/`. The counts come from the raw result lines in `evidence/mutation/backend_results_worker{1,2,3}.txt`; the survivor counts match the number of mutants in each `survivors_<module>.diff`. They were checked against the raw worker folders in `results.zip` (`mutation/results.txt`, `w2/results.txt`, `w3/results.txt`, the mutmut logs and caches) and the Stryker log (`mutation/stryker_run.txt`: 609 tests in the initial run, 176 min 8 s). All the figures match. The discarded first attempt is kept in `mutation/invalid_run1/`.


Figure 1: Backend mutation score per module (mutmut 2.5.1, 30 Nov – 1 Dec 2026)

**Not tested.** Each module had a 4-hour limit. Five mutants of `lifecycle.py` and three of `fidelity.py` were not reached, so they are left out of those two scores.

### 4.1 `app/core/permissions.py`: stopped by decision

Its tests check every permission against every role on PostgreSQL (`tests/permissions/test_matrix.py`). Each mutant took about **10 minutes**, so the whole module would have taken about **36 hours**. The run was stopped after 28 of the 215 mutants. The 32.1% describes those 28 mutants only and is **not** a score for the module. The partial mutmut cache is kept. A full run was not done.

### 4.2 Comparison with the earlier run

An earlier run on 28 Nov (`main` at `eea5be7`, using only each module's own test file) scored `lint/engine.py` **60.7%** and `consequences/risk.py` **51.4%**. The boundary tests written against its survivors raised these to **76.8%** and **86.5%**. `risk.py` now has 52 mutants instead of 37, because Sprint 6 (US-08) added the High-severity rule to it.

| **Module** | **28 Nov run** | **30 Nov – 1 Dec run** | **What changed** |
|---|---|---|---|
| app/lint/engine.py | 60.7% (22 of 56 survived) | 76.8% (13 of 56 survived) | `lint/test_engine_boundaries.py`: band edges at exactly 80 and 50, `info` weight 3, score floor at 0 |
| app/consequences/risk.py | 51.4% (18 of 37 survived) | 86.5% (7 of 52 survived) | `consequences/test_risk_boundaries.py`: affected counts 2, 3, 10 and 11, the stale check, singular and plural reasons; plus `test_risk_severity.py` on `main` |

**Example: how a boundary test kills a mutant.** In `risk.py`, `count > MANY_AFFECTED` (10) changed to `count >= MANY_AFFECTED` gives a different answer only at exactly 10 affected requirements:

| **Affected count** | **Original** `count > 10` | **Mutant** `count >= 10` | **Test expects** |
|---|---|---|---|
| 10 | medium (because `>= 3`) | **high** | `medium`, so the mutant fails the test and is killed |
| 11 | high | high | high |

## 5. Frontend Results (Stryker)

| **File** | **Mutants** | **Killed** | **Survived** | **Timeout / no coverage / errors** | **Score** |
|---|---|---|---|---|---|
| features/channels/mentions.ts | 48 | 44 | 4 | 0 | **91.67%** |
| features/composer/ears.ts | 47 | 41 | 6 | 0 | **87.23%** |
| features/composer/authoring.ts | 86 | 74 | 12 | 0 | **86.05%** |
| features/map/history.ts | 62 | 53 | 9 | 0 | **85.48%** |
| features/members/decisionRules.ts | 53 | 45 | 8 | 0 | **84.91%** |
| app/usePermissions.ts | 39 | 28 | 11 | 0 | **71.79%** |
| features/findings/suggestions.ts | 49 | 34 | 15 | 0 | **69.39%** |
| features/analytics/changes.ts | 97 | 65 | 32 | 0 | **67.01%** |
| features/channels/runs.ts | 6 | 4 | 2 | 0 | **66.67%** |
| **All 9 files** | **487** | **388** | **99** | **0** | **79.67%** |

All paths are under `frontend/src/`. Every mutant was covered by at least one test (no "no coverage" mutants).


Figure 2: Frontend mutation score per file (Stryker 8.7.1)

**What survived.** 72 of the 99 survivors are string, array or object literals. Most are TanStack Query cache keys, such as `queryKey: ["graph-revisions", projectId]` changed to `[]` or `""`, and the names of the query-string parameters they send. Each test renders one query at a time, so a wrong key is not noticed. In the real app a wrong key could serve stale data, so the keys need direct tests.

**Other real gaps:**

| **File and line** | **Surviving mutant** | **Missing test** |
|---|---|---|
| `composer/authoring.ts`, line 52 | `score >= 50` → `score > 50` | The "fair" band is not tested at exactly 50 (the same boundary as `lint/engine.py` on the backend) |
| `channels/mentions.ts`, line 32 | The longest-name-first sort removed | No test has a mention name that is a prefix of another |
| `composer/ears.ts`, line 10 | The regular expression `/^the\s+/i` weakened | No test has "the" in the middle of a system name |
| `findings/suggestions.ts`, lines 71–72 | The polling `refetchInterval` removed | The 3-second polling while a suggestion is pending is not tested |

## 6. Reading the Backend Survivors

### 6.1 What the 246 survivors are

| **Kind** | **Count** | **Meaning** |
|---|---|---|
| Type alias, default or decorator | 22 | e.g. `Literal["low", …]` → `Literal["XXlowXX", …]`, `@dataclass(frozen=True)` → `frozen=False`, `@cache` removed. Almost all are **equivalent**: behaviour does not change, so no test can kill them |
| String literal changed | 131 | Error and log messages, reason texts, labels. Mostly the exact wording is not asserted. Some are regular expressions wrapped in `XX…XX`, which **do** change behaviour |
| Logic or value changed | 93 | Comparisons, `or`↔`and`, constants ±1, defaults to `None` or `""`. **These are real test gaps**, apart from a few equivalent cases |

### 6.2 Examples

Copied from `evidence/mutation_testing.md`, which took them from `evidence/mutation/survivors_*.diff`:

```
# app/consequences/risk.py: equivalent (a type alias is not used at runtime)
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = Literal["XXlowXX", "medium", "high"]
```

```
# app/consequences/risk.py: real gap (the high-severity filter is not checked at its edge)
-    severe = [e for e in delta.get("still_open", []) if e.get("severity") == "high"]
+    severe = [e for e in delta.get("still_open", []) if e.get("severity") != "high"]
```

```
# app/services/lifecycle.py: real gap (no test uses a reason exactly 3 characters long)
-MIN_REASON = 3
+MIN_REASON = 4
```

```
# app/srs/fidelity.py: real gap (no test text is exactly 25 characters long)
-MIN_FOREIGN_TEXT = 25  # shorter texts ("Log in.") would match by accident
+MIN_FOREIGN_TEXT = 26
```

```
# app/services/agreement.py: real gap (the fallback label is not asserted)
-        label = requirement.source_req_id or "The requirement"
+        label = requirement.source_req_id and "The requirement"
```

```
# app/core/security.py: equivalent (both sides use the same constant, so a token still round-trips)
-JWT_AUDIENCE = "rcd-api"
+JWT_AUDIENCE = "XXrcd-apiXX"
```

```
# app/lint/engine.py: equivalent (removing the cache only changes speed)
-@cache
```

```
# app/ingestion/segmentation/rules.py: changes behaviour (the anchored pattern can no longer match)
-TOC_LINE_PATTERN = re.compile(r"(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$")
+TOC_LINE_PATTERN = re.compile(r"XX(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$XX")
```

The last example changes behaviour but survives, so no selected test depends on the table-of-contents pattern matching a line. That pattern needs a direct test.

### 6.3 Equivalent mutants (cannot be killed)

| **Kind** | **Example** | **Why equivalent** |
|---|---|---|
| `Literal[...]` type aliases | `RiskLevel`, `Severity`, `Quality` values changed, or the alias set to `None` | Type hints are not checked at run time |
| `@dataclass(frozen=True)` → `frozen=False` | Result and payload dataclasses | Nothing mutates the instances |
| `@cache` or `@lru_cache` removed | lint.engine.catalogue() | Only speed changes |
| Constants written and checked from the same name | `JWT_ISSUER`, `JWT_AUDIENCE`, token-type constants | Encoding and decoding use the same constant, so a token still round-trips |
| Probably equivalent, not proven | Defensive guards marked `# pragma: no cover`, e.g. `if requirement is None or project is None` → `and` | No test reaches these guards |

Leaving out only the 22 typing and decorator mutants raises the 10-module score from 73.9% to **75.7%** (695 of 919).

## 7. What Was Not Done, and the Plan

| **Item** | **Status** | **Plan** |
|---|---|---|
| `app/core/permissions.py` in full | Stopped after 28 of 215 mutants (about 10 min per mutant, about 36 h in total); partial cache kept | Run overnight on a dedicated machine, or select only the matrix rows that touch each mutated line. |
| 8 mutants in `lifecycle.py` (5) and `fidelity.py` (3) | Not reached within the 4-hour limit per module | Resume from the mutmut cache. |
| Tests that kill the survivors of this run | Not written yet | Boundary values 3 (`MIN_REASON`), 25 (`MIN_FOREIGN_TEXT`) and 50 (frontend "fair" band); label fallbacks in `agreement.py`; exact message texts; the TOC pattern; TanStack Query keys |
| A re-run after those tests | Not done | Re-run the same 10 modules and 9 files. Not done |
| Other backend modules and frontend components (`.tsx`) | Not mutated; only the 11 backend modules and 9 frontend logic files were chosen | Next candidates: `search/rule_checker.py` (in the script's default module list, but no result was recorded), `services/change_requests.py`, `api/client.ts` |
| Re-running on `main` | PR #133 was closed; `main` got its coverage tests from #145 and #150 instead | Re-run mutation testing on `main` with those tests (not done) |

## 8. Lessons

- **100% branch coverage is not enough.** `score_of` in `lint/engine.py` was fully branch-covered, yet the bands at exactly 80 and 50 were not checked until mutation testing showed it. The same gap appears in the frontend copy of the rule (`authoring.ts`).
- **Choose the tests per module.** Selecting tests by per-test coverage meant every mutated line met at least one test. It also showed that the strongest tests for `permissions.py` are too slow to run per mutant.
- **Assert exact outputs where people read them.** Reason texts, labels and singular or plural forms survived where tests checked only the level.
- **Restore pristine code between runs.** A crash that left files mutated made a whole first attempt unusable.
- **Record equivalent mutants explicitly**, so that the score is not misread.

## Appendix — Every Surviving Backend Mutant

From `evidence/mutation/survivors_<module>.diff`. The full frontend list is in `evidence/mutation/frontend_stryker_report.html`.

### survivors_app_classification_prompting.py.diff (20 survivors)

```
# mutant 21
-MAX_PATTERN_MATCHES = 8
+MAX_PATTERN_MATCHES = 9
```

```
# mutant 22
-MAX_PATTERN_MATCHES = 8
+MAX_PATTERN_MATCHES = None
```

```
# mutant 23
-
-@cache
```

```
# mutant 30
-        raise FileNotFoundError(f"No prompt {name!r} for version {version!r} (looked for {path})")
+        raise FileNotFoundError(f"XXNo prompt {name!r} for version {version!r} (looked for {path})XX")
```

```
# mutant 32
-
-@cache
```

```
# mutant 38
-            raise FileNotFoundError(f"No category prompt {name!r} for version {version!r}")
+            raise FileNotFoundError(f"XXNo category prompt {name!r} for version {version!r}XX")
```

```
# mutant 40
-    return "# Categories\n\n" + "\n\n".join(parts)
+    return "XX# Categories\n\nXX" + "\n\n".join(parts)
```

```
# mutant 42
-    return "# Categories\n\n" + "\n\n".join(parts)
+    return "# Categories\n\n" + "XX\n\nXX".join(parts)
```

```
# mutant 43
-
-@cache
```

```
# mutant 53
-            if all(match.group(0).lower() != term.lower() for term, _ in found):
+            if all(match.group(1).lower() != term.lower() for term, _ in found):
```

```
# mutant 55
-                found.append((match.group(0), message))
+                found.append((match.group(1), message))
```

```
# mutant 58
-        return ""
+        return "XXXX"
```

```
# mutant 59
-    lines = "\n".join(f'"{_as_data(term)}" — {_as_data(message)}' for term, message in matches)
+    lines = "XX\nXX".join(f'"{_as_data(term)}" — {_as_data(message)}' for term, message in matches)
```

```
# mutant 60
-    lines = "\n".join(f'"{_as_data(term)}" — {_as_data(message)}' for term, message in matches)
+    lines = "\n".join(f'XX"{_as_data(term)}" — {_as_data(message)}XX' for term, message in matches)
```

```
# mutant 62
-    return f"<pattern_matches>\n{lines}\n</pattern_matches>\n\n"
+    return f"XX<pattern_matches>\n{lines}\n</pattern_matches>\n\nXX"
```

```
# mutant 63
-    return json.dumps(model.model_json_schema(), indent=2)
+    return json.dumps(model.model_json_schema(), indent=3)
```

```
# mutant 65
-    return f"{context_pack}\n\n" if context_pack else ""
+    return f"XX{context_pack}\n\nXX" if context_pack else ""
```

```
# mutant 66
-    return f"{context_pack}\n\n" if context_pack else ""
+    return f"{context_pack}\n\n" if context_pack else "XXXX"
```

```
# mutant 67
-    context_pack: str = "",
+    context_pack: str = "XXXX",
```

```
# mutant 72
-    context_pack: str = "",
+    context_pack: str = "XXXX",
```

### survivors_app_consequences_delta.py.diff (12 survivors)

```
# mutant 1
-Entry = dict[str, Any]
+Entry = None
```

```
# mutant 10
-            if other != requirement.id:
+            if other == requirement.id:
```

```
# mutant 16
-        "labels": [labels.get(i, "?") for i in ids],
+        "labels": [labels.get(i, "XX?XX") for i in ids],
```

```
# mutant 40
-                    f"On {', '.join(labels.get(i, '?') for i in ids)}; this change does not touch it",
+                    f"On {'XX, XX'.join(labels.get(i, '?') for i in ids)}; this change does not touch it",
```

```
# mutant 41
-                    f"On {', '.join(labels.get(i, '?') for i in ids)}; this change does not touch it",
+                    f"On {', '.join(labels.get(i, 'XX?XX') for i in ids)}; this change does not touch it",
```

```
# mutant 42
-                    f"On {', '.join(labels.get(i, '?') for i in ids)}; this change does not touch it",
+                    f"XXOn {', '.join(labels.get(i, '?') for i in ids)}; this change does not touch itXX",
```

```
# mutant 50
-                _entry(finding, category, ids, labels, f"{source} leaves the baseline")
+                _entry(finding, category, ids, labels, f"XX{source} leaves the baselineXX")
```

```
# mutant 63
-                _entry(finding, category, ids, labels, "Not re-checked against the new text")
+                _entry(finding, category, ids, labels, "XXNot re-checked against the new textXX")
```

```
# mutant 75
-                    f"Found by checking the new text against {outcome.label}",
+                    f"XXFound by checking the new text against {outcome.label}XX",
```

```
# mutant 87
-                    f"Two steps away through {affected.path[1]}: re-run before approving",
+                    f"Two steps away through {affected.path[2]}: re-run before approving",
```

```
# mutant 88
-                    f"Two steps away through {affected.path[1]}: re-run before approving",
+                    f"XXTwo steps away through {affected.path[1]}: re-run before approvingXX",
```

```
# mutant 89
-                    source="ai",
+                    source="XXaiXX",
```

### survivors_app_consequences_risk.py.diff (7 survivors)

```
# mutant 1
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = Literal["XXlowXX", "medium", "high"]
```

```
# mutant 2
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = Literal["low", "XXmediumXX", "high"]
```

```
# mutant 3
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = Literal["low", "medium", "XXhighXX"]
```

```
# mutant 4
-RiskLevel = Literal["low", "medium", "high"]
+RiskLevel = None
```

```
# mutant 13
-            continue
+            break
```

```
# mutant 27
-    severe = [e for e in delta.get("still_open", []) if e.get("severity") == "high"]
+    severe = [e for e in delta.get("still_open", []) if e.get("severity") != "high"]
```

```
# mutant 30
-            f"{len(severe)} High-severity finding{'s' * (len(severe) != 1)} stay"
+            f"{len(severe)} High-severity finding{'XXsXX' * (len(severe) != 1)} stay"
```

### survivors_app_core_security.py.diff (16 survivors)

```
# mutant 3
-JWT_ISSUER = "ai-requirements-conflict-detector"
+JWT_ISSUER = "XXai-requirements-conflict-detectorXX"
```

```
# mutant 5
-JWT_AUDIENCE = "rcd-api"
+JWT_AUDIENCE = "XXrcd-apiXX"
```

```
# mutant 7
-TOKEN_TYPE_ACCESS = "access"  # noqa: S105 — a claim value, not a credential
+TOKEN_TYPE_ACCESS = "XXaccessXX"  # noqa: S105 — a claim value, not a credential
```

```
# mutant 8
-TOKEN_TYPE_ACCESS = "access"  # noqa: S105 — a claim value, not a credential
+TOKEN_TYPE_ACCESS = None  # noqa: S105 — a claim value, not a credential
```

```
# mutant 9
-TOKEN_TYPE_REFRESH = "refresh"  # noqa: S105 — a claim value, not a credential
+TOKEN_TYPE_REFRESH = "XXrefreshXX"  # noqa: S105 — a claim value, not a credential
```

```
# mutant 10
-TOKEN_TYPE_REFRESH = "refresh"  # noqa: S105 — a claim value, not a credential
+TOKEN_TYPE_REFRESH = None  # noqa: S105 — a claim value, not a credential
```

```
# mutant 11
-_CLOCK_SKEW_LEEWAY_SECONDS = 10
+_CLOCK_SKEW_LEEWAY_SECONDS = 11
```

```
# mutant 17
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 19
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 23
-        raise WeakPasswordError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long")
+        raise WeakPasswordError(f"XXPassword must be at least {MIN_PASSWORD_LENGTH} characters longXX")
```

```
# mutant 25
-        raise WeakPasswordError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters long")
+        raise WeakPasswordError(f"XXPassword must be at most {MAX_PASSWORD_LENGTH} characters longXX")
```

```
# mutant 60
-        options={"require": ["exp", "iat", "sub", "jti", "iss", "aud", *extra_required]},
+        options={"XXrequireXX": ["exp", "iat", "sub", "jti", "iss", "aud", *extra_required]},
```

```
# mutant 67
-        options={"require": ["exp", "iat", "sub", "jti", "iss", "aud", *extra_required]},
+        options={"require": ["exp", "iat", "sub", "jti", "iss", "aud", /extra_required]},
```

```
# mutant 71
-        raise TokenError("Unexpected token type")
+        raise TokenError("XXUnexpected token typeXX")
```

```
# mutant 78
-        raise TokenError("Invalid or expired token") from exc
+        raise TokenError("XXInvalid or expired tokenXX") from exc
```

```
# mutant 84
-        raise TokenError("Invalid or expired token") from exc
+        raise TokenError("XXInvalid or expired tokenXX") from exc
```

### survivors_app_ingestion_segmentation_rules.py.diff (5 survivors)

```
# mutant 1
-    "AES|CVE|COVID|EN|HTTP|HTTPS|IEC|IEEE|IPV|ISBN|ISO|MD|PCI|RFC|SHA|SSL|TLS|UTF|WCAG"
+    "XXAES|CVE|COVID|EN|HTTP|HTTPS|IEC|IEEE|IPV|ISBN|ISO|MD|PCI|RFC|SHA|SSL|TLS|UTF|WCAGXX"
```

```
# mutant 15
-TOC_LINE_PATTERN = re.compile(r"(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$")
+TOC_LINE_PATTERN = re.compile(r"XX(?:\.{3,}|…+|(?:\s\.){3,}|\t)\s*\d+\s*$XX")
```

```
# mutant 19
-    r"^(?:(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?|[-–]\s*\d+\s*[-–])$", re.IGNORECASE
+    r"XX^(?:(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?|[-–]\s*\d+\s*[-–])$XX", re.IGNORECASE
```

```
# mutant 20
-PAGE_NUMBER_PATTERN = re.compile(
-    r"^(?:(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?|[-–]\s*\d+\s*[-–])$", re.IGNORECASE
-)
+PAGE_NUMBER_PATTERN = None
```

```
# mutant 26
-    r"|abbreviations|references|revision|history|appendix|acknowledg\w*|conventions"
+    r"XX|abbreviations|references|revision|history|appendix|acknowledg\w*|conventionsXX"
```

### survivors_app_lint_engine.py.diff (13 survivors)

```
# mutant 13
-Severity = Literal["info", "warning", "error"]
+Severity = Literal["XXinfoXX", "warning", "error"]
```

```
# mutant 14
-Severity = Literal["info", "warning", "error"]
+Severity = Literal["info", "XXwarningXX", "error"]
```

```
# mutant 15
-Severity = Literal["info", "warning", "error"]
+Severity = Literal["info", "warning", "XXerrorXX"]
```

```
# mutant 16
-Severity = Literal["info", "warning", "error"]
+Severity = None
```

```
# mutant 17
-Quality = Literal["good", "fair", "poor"]
+Quality = Literal["XXgoodXX", "fair", "poor"]
```

```
# mutant 18
-Quality = Literal["good", "fair", "poor"]
+Quality = Literal["good", "XXfairXX", "poor"]
```

```
# mutant 19
-Quality = Literal["good", "fair", "poor"]
+Quality = Literal["good", "fair", "XXpoorXX"]
```

```
# mutant 20
-Quality = Literal["good", "fair", "poor"]
+Quality = None
```

```
# mutant 21
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 23
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 25
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 27
-
-@cache
```

```
# mutant 30
-
-@cache
```

### survivors_app_services_agreement.py.diff (49 survivors)

```
# mutant 1
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 4
-        return {"code": self.code, "message": self.message}
+        return {"code": self.code, "XXmessageXX": self.message}
```

```
# mutant 8
-                "approvals_missing",
+                "XXapprovals_missingXX",
```

```
# mutant 9
-                "reviewer_missing",
+                "XXreviewer_missingXX",
```

```
# mutant 10
-                "compliance_missing",
+                "XXcompliance_missingXX",
```

```
# mutant 11
-                "changes_requested",
+                "XXchanges_requestedXX",
```

```
# mutant 12
-                "decision_missing",
+                "XXdecision_missingXX",
```

```
# mutant 13
-                "rule_reviewer_missing",
+                "XXrule_reviewer_missingXX",
```

```
# mutant 20
-        if requirement is None or project is None:  # pragma: no cover
+        if requirement is None and project is None:  # pragma: no cover
```

```
# mutant 21
-            return [Unmet("not_open", "The requirement is gone")]
+            return [Unmet("XXnot_openXX", "The requirement is gone")]
```

```
# mutant 22
-            return [Unmet("not_open", "The requirement is gone")]
+            return [Unmet("not_open", "XXThe requirement is goneXX")]
```

```
# mutant 24
-        label = requirement.source_req_id or "The requirement"
+        label = requirement.source_req_id or "XXThe requirementXX"
```

```
# mutant 25
-        label = requirement.source_req_id or "The requirement"
+        label = requirement.source_req_id and "The requirement"
```

```
# mutant 26
-        label = requirement.source_req_id or "The requirement"
+        label = None
```

```
# mutant 28
-                    "not_open", f"The change request is {change_request.status.replace('_', ' ')}"
+                    "XXnot_openXX", f"The change request is {change_request.status.replace('_', ' ')}"
```

```
# mutant 29
-                    "not_open", f"The change request is {change_request.status.replace('_', ' ')}"
+                    "not_open", f"The change request is {change_request.status.replace('XX_XX', ' ')}"
```

```
# mutant 30
-                    "not_open", f"The change request is {change_request.status.replace('_', ' ')}"
+                    "not_open", f"The change request is {change_request.status.replace('_', 'XX XX')}"
```

```
# mutant 31
-                    "not_open", f"The change request is {change_request.status.replace('_', ' ')}"
+                    "not_open", f"XXThe change request is {change_request.status.replace('_', ' ')}XX"
```

```
# mutant 34
-                    f"{label} is at v{requirement.current_version}; the proposal was written against "
+                    f"XX{label} is at v{requirement.current_version}; the proposal was written against XX"
```

```
# mutant 35
-                    f"v{change_request.base_version}",
+                    f"XXv{change_request.base_version}XX",
```

```
# mutant 41
-        if report is None or not ran_on_this:
+        if report is None and not ran_on_this:
```

```
# mutant 43
-            unmet.append(Unmet("checks_pending", "The checks have not run on this revision yet"))
+            unmet.append(Unmet("checks_pending", "XXThe checks have not run on this revision yetXX"))
```

```
# mutant 44
-            unmet.append(Unmet("checks_pending", "The checks are stale: run them again"))
+            unmet.append(Unmet("XXchecks_pendingXX", "The checks are stale: run them again"))
```

```
# mutant 45
-            unmet.append(Unmet("checks_pending", "The checks are stale: run them again"))
+            unmet.append(Unmet("checks_pending", "XXThe checks are stale: run them againXX"))
```

```
# mutant 49
-            if r.decision == APPROVE and reviewer != change_request.proposer_id
+            if r.decision == APPROVE or reviewer != change_request.proposer_id
```

```
# mutant 53
-                    f"{len(approvers)} of {project.required_approvals} required approval"
+                    f"XX{len(approvers)} of {project.required_approvals} required approvalXX"
```

```
# mutant 54
-                    f"{'s' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}",
+                    f"{'XXsXX' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}",
```

```
# mutant 56
-                    f"{'s' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}",
+                    f"{'s' * (project.required_approvals == 1)} on revision {change_request.proposal_revision}",
```

```
# mutant 57
-                    f"{'s' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}",
+                    f"{'s' * (project.required_approvals != 2)} on revision {change_request.proposal_revision}",
```

```
# mutant 58
-                    f"{'s' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}",
+                    f"XX{'s' * (project.required_approvals != 1)} on revision {change_request.proposal_revision}XX",
```

```
# mutant 61
-            if r.required and r.reason in ("owner", "direct_conflict")
+            if r.required and r.reason in ("owner", "XXdirect_conflictXX")
```

```
# mutant 62
-            if r.required and r.reason in ("owner", "direct_conflict")
+            if r.required or r.reason in ("owner", "direct_conflict")
```

```
# mutant 67
-                    f"{len(missing)} required reviewer{'s' * (len(missing) != 1)} "
+                    f"{len(missing)} required reviewer{'XXsXX' * (len(missing) != 1)} "
```

```
# mutant 69
-                    f"{len(missing)} required reviewer{'s' * (len(missing) != 1)} "
+                    f"{len(missing)} required reviewer{'s' * (len(missing) == 1)} "
```

```
# mutant 70
-                    f"{len(missing)} required reviewer{'s' * (len(missing) != 1)} "
+                    f"{len(missing)} required reviewer{'s' * (len(missing) != 2)} "
```

```
# mutant 71
-                    f"{len(missing)} required reviewer{'s' * (len(missing) != 1)} "
+                    f"XX{len(missing)} required reviewer{'s' * (len(missing) != 1)} XX"
```

```
# mutant 72
-                    f"(owner or conflicting owner) still to approve",
+                    f"XX(owner or conflicting owner) still to approveXX",
```

```
# mutant 78
-                        f"{label} is protected: a compliance reviewer must approve",
+                        f"XX{label} is protected: a compliance reviewer must approveXX",
```

```
# mutant 81
-                Unmet("changes_requested", "A reviewer asked for changes to this revision")
+                Unmet("changes_requested", "XXA reviewer asked for changes to this revisionXX")
```

```
# mutant 88
-                        f"{len(high)} High-severity finding{'s' * (len(high) != 1)} open on {label}: "
+                        f"{len(high)} High-severity finding{'XXsXX' * (len(high) != 1)} open on {label}: "
```

```
# mutant 90
-                        f"{len(high)} High-severity finding{'s' * (len(high) != 1)} open on {label}: "
+                        f"{len(high)} High-severity finding{'s' * (len(high) == 1)} open on {label}: "
```

```
# mutant 91
-                        f"{len(high)} High-severity finding{'s' * (len(high) != 1)} open on {label}: "
+                        f"{len(high)} High-severity finding{'s' * (len(high) != 2)} open on {label}: "
```

```
# mutant 92
-                        f"{len(high)} High-severity finding{'s' * (len(high) != 1)} open on {label}: "
+                        f"XX{len(high)} High-severity finding{'s' * (len(high) != 1)} open on {label}: XX"
```

```
# mutant 93
-                        "resolve it or accept the risk with a reason",
+                        "XXresolve it or accept the risk with a reasonXX",
```

```
# mutant 95
-        decision, facts = decision_rules.decision_for(db, change_request, store=False)
+        decision, facts = decision_rules.decision_for(db, change_request, store=True)
```

```
# mutant 108
-                    f"{engine.sentence(project, decision, facts)}: their approval is needed",
+                    f"XX{engine.sentence(project, decision, facts)}: their approval is neededXX",
```

```
# mutant 111
-            if not named & approvers:
+            if  named & approvers:
```

```
# mutant 114
-                          f"A reviewer the rule {decision.rule_name} requires has not approved")
+                          f"XXA reviewer the rule {decision.rule_name} requires has not approvedXX")
```

```
# mutant 115
-                break
+                continue
```

### survivors_app_services_decision_rules.py.diff (42 survivors)

```
# mutant 3
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 6
-    category: str | None = None
+    category: str | None = ""
```

```
# mutant 9
-    req_types: frozenset[str] = frozenset()
+    req_types: frozenset[str] = None
```

```
# mutant 11
-    protected: bool = False
+    protected: bool = None
```

```
# mutant 12
-    owner_ids: frozenset[uuid.UUID] = frozenset()
+    owner_ids: frozenset[uuid.UUID] = None
```

```
# mutant 13
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 16
-    owner_role_id: str | None = None
+    owner_role_id: str | None = ""
```

```
# mutant 18
-    owner_user_id: str | None = None
+    owner_user_id: str | None = ""
```

```
# mutant 20
-    optional_reviewers: list[dict[str, str]] = field(default_factory=list)
+    optional_reviewers: list[dict[str, str]] = None
```

```
# mutant 36
-        and (rule.match_req_type is None or rule.match_req_type in facts.req_types)
+        and (rule.match_req_type is None or rule.match_req_type not in facts.req_types)
```

```
# mutant 44
-    labels = db.scalars(select(Issue.labels).where(Issue.finding_id == finding_id)).all()
+    labels = db.scalars(select(Issue.labels).where(Issue.finding_id != finding_id)).all()
```

```
# mutant 48
-    finding = db.get(Finding, issue.finding_id) if issue.finding_id else None
+    finding = None
```

```
# mutant 52
-        category=next((f.category.value for f in findings if f is not None), None),
+        category=next((f.category.value for f in findings if f is  None), None),
```

```
# mutant 76
-        return self.spec_users(project, {"kind": decision.owner_kind, "id": spec_id or ""})
+        return self.spec_users(project, {"kind": decision.owner_kind, "id": spec_id or "XXXX"})
```

```
# mutant 79
-        if decision.owner_kind == ROLE and decision.owner_role_id:
+        if decision.owner_kind == ROLE or decision.owner_role_id:
```

```
# mutant 81
-            names = ", ".join(u.full_name for u in owners) or "nobody holds it yet"
+            names = "XX, XX".join(u.full_name for u in owners) or "nobody holds it yet"
```

```
# mutant 82
-            names = ", ".join(u.full_name for u in owners) or "nobody holds it yet"
+            names = ", ".join(u.full_name for u in owners) or "XXnobody holds it yetXX"
```

```
# mutant 85
-            return f"{role.name if role else 'a deleted role'} ({names})"
+            return f"{role.name if role else 'XXa deleted roleXX'} ({names})"
```

```
# mutant 87
-        if decision.owner_kind == REQUIREMENT_OWNER:
+        if decision.owner_kind != REQUIREMENT_OWNER:
```

```
# mutant 88
-            names = " or ".join(u.full_name for u in owners)
+            names = "XX or XX".join(u.full_name for u in owners)
```

```
# mutant 89
-            names = " or ".join(u.full_name for u in owners)
+            names = None
```

```
# mutant 90
-            return f"the requirement owner ({names})" if names else "the requirement owner"
+            return f"XXthe requirement owner ({names})XX" if names else "the requirement owner"
```

```
# mutant 91
-            return f"the requirement owner ({names})" if names else "the requirement owner"
+            return f"the requirement owner ({names})" if names else "XXthe requirement ownerXX"
```

```
# mutant 93
-        return owners[0].full_name if owners else "a former member"
+        return owners[0].full_name if owners else "XXa former memberXX"
```

```
# mutant 95
-        return f"Decides: {self.owner_name(decision, owners)} — rule {decision.rule_name}"
+        return f"XXDecides: {self.owner_name(decision, owners)} — rule {decision.rule_name}XX"
```

```
# mutant 109
-Decidable = Finding | Issue | ChangeRequest
+Decidable = None
```

```
# mutant 121
-            "A reviewer needs a role or a member id", code="bad_reviewer"
+            "XXA reviewer needs a role or a member idXX", code="bad_reviewer"
```

```
# mutant 128
-            raise BadRequestError("That role is not in this workspace", code="unknown_role")
+            raise BadRequestError("XXThat role is not in this workspaceXX", code="unknown_role")
```

```
# mutant 135
-            raise BadRequestError("That person is not a member here", code="unknown_member")
+            raise BadRequestError("XXThat person is not a member hereXX", code="unknown_member")
```

```
# mutant 137
-        raise BadRequestError("A reviewer is a role or a user", code="bad_reviewer")
+        raise BadRequestError("XXA reviewer is a role or a userXX", code="bad_reviewer")
```

```
# mutant 141
-            details={"project_id": str(project.id), "decision_rule_id": str(rule.id)},
+            details={"XXproject_idXX": str(project.id), "decision_rule_id": str(rule.id)},
```

```
# mutant 142
-            details={"project_id": str(project.id), "decision_rule_id": str(rule.id)},
+            details={"project_id": str(project.id), "XXdecision_rule_idXX": str(rule.id)},
```

```
# mutant 143
-    if rule.is_default and any(changes.get(name) is not None for name in MATCH_FIELDS):
+    if rule.is_default and any(changes.get(name) is  None for name in MATCH_FIELDS):
```

```
# mutant 145
-        raise BadRequestError("The default rule matches everything", code="default_has_no_match")
+        raise BadRequestError("XXThe default rule matches everythingXX", code="default_has_no_match")
```

```
# mutant 147
-    for name in ("name", "priority", *MATCH_FIELDS):
+    for name in ("XXnameXX", "priority", *MATCH_FIELDS):
```

```
# mutant 153
-    if "owner_kind" in changes or "owner_id" in changes:
+    if "owner_kind" in changes or "XXowner_idXX" in changes:
```

```
# mutant 172
-            raise BadRequestError("Unknown decision owner kind", code="bad_owner")
+            raise BadRequestError("XXUnknown decision owner kindXX", code="bad_owner")
```

```
# mutant 175
-    for name in ("required_reviewers", "optional_reviewers"):
+    for name in ("required_reviewers", "XXoptional_reviewersXX"):
```

```
# mutant 181
-            "A rule must match something: the default rule already matches everything",
+            "XXA rule must match something: the default rule already matches everythingXX",
```

```
# mutant 187
-        raise BadRequestError("A rule must match something", code="match_required")
+        raise BadRequestError("XXA rule must match somethingXX", code="match_required")
```

```
# mutant 189
-        raise ConflictError("The default rule cannot be deleted", code="default_rule")
+        raise ConflictError("XXThe default rule cannot be deletedXX", code="default_rule")
```

```
# mutant 190
-        raise ConflictError("The default rule cannot be deleted", code="default_rule")
+        raise ConflictError("The default rule cannot be deleted", code="XXdefault_ruleXX")
```

### survivors_app_services_lifecycle.py.diff (47 survivors)

```
# mutant 1
-S = RequirementState
+S = None
```

```
# mutant 2
-MIN_REASON = 3
+MIN_REASON = 4
```

```
# mutant 4
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 5
-
-@dataclass(frozen=True)
```

```
# mutant 7
-    needs_reason: bool = False
+    needs_reason: bool = None
```

```
# mutant 9
-    author_only: bool = False
+    author_only: bool = None
```

```
# mutant 20
-@dataclass(frozen=True)
+@dataclass(frozen=False)
```

```
# mutant 22
-    open_high_findings: list[uuid.UUID] = field(default_factory=list)
+    open_high_findings: list[uuid.UUID] = None
```

```
# mutant 23
-    needs_signoff: bool = False  # protected and not signed off on the current version
+    needs_signoff: bool = True  # protected and not signed off on the current version
```

```
# mutant 24
-    needs_signoff: bool = False  # protected and not signed off on the current version
+    needs_signoff: bool = None  # protected and not signed off on the current version
```

```
# mutant 27
-                & (
+                | (
```

```
# mutant 28
-                    (CandidatePair.classification_status != ClassificationStatus.DONE)
+                    (CandidatePair.classification_status == ClassificationStatus.DONE)
```

```
# mutant 29
-                    | CandidatePair.a_version.is_distinct_from(version)
+                    & CandidatePair.a_version.is_distinct_from(version)
```

```
# mutant 31
-                & (
+                | (
```

```
# mutant 32
-                    (CandidatePair.classification_status != ClassificationStatus.DONE)
+                    (CandidatePair.classification_status == ClassificationStatus.DONE)
```

```
# mutant 33
-                    | CandidatePair.b_version.is_distinct_from(version)
+                    & CandidatePair.b_version.is_distinct_from(version)
```

```
# mutant 34
-        .limit(1)
+        .limit(2)
```

```
# mutant 42
-            CandidatePair.requirement_a_id == requirement.id,
+            CandidatePair.requirement_a_id != requirement.id,
```

```
# mutant 43
-            CandidatePair.requirement_b_id == requirement.id,
+            CandidatePair.requirement_b_id != requirement.id,
```

```
# mutant 56
-            continue
+            break
```

```
# mutant 57
-    accepted_risk: bool = False,
+    accepted_risk: bool = True,
```

```
# mutant 61
-        raise ConflictError("The requirement no longer exists", code="gone")
+        raise ConflictError("XXThe requirement no longer existsXX", code="gone")
```

```
# mutant 65
-        raise ConflictError(f"The requirement is already {target.value}", code="no_change")
+        raise ConflictError(f"XXThe requirement is already {target.value}XX", code="no_change")
```

```
# mutant 68
-            "Deprecating an agreed requirement needs an approved deprecation request",
+            "XXDeprecating an agreed requirement needs an approved deprecation requestXX",
```

```
# mutant 72
-            f"A requirement cannot go from {source.value} to {target.value}",
+            f"XXA requirement cannot go from {source.value} to {target.value}XX",
```

```
# mutant 77
-        raise ForbiddenError("Only its author can withdraw a proposed requirement")
+        raise ForbiddenError("XXOnly its author can withdraw a proposed requirementXX")
```

```
# mutant 79
-            "The requirement changed since you read it; review the current text",
+            "XXThe requirement changed since you read it; review the current textXX",
```

```
# mutant 87
-    if (move.needs_reason or accepted_risk) and (reason is None or len(reason) < MIN_REASON):
+    if (move.needs_reason or accepted_risk) and (reason is None or len(reason) <= MIN_REASON):
```

```
# mutant 90
-        raise BadRequestError("Give a reason for this decision", code="reason_required")
+        raise BadRequestError("XXGive a reason for this decisionXX", code="reason_required")
```

```
# mutant 92
-    risk_taken = False
+    risk_taken = True
```

```
# mutant 93
-    risk_taken = False
+    risk_taken = None
```

```
# mutant 97
-                "Analysis has not finished on the current text", code="analysis_not_current"
+                "XXAnalysis has not finished on the current textXX", code="analysis_not_current"
```

```
# mutant 99
-                "A compliance reviewer must sign off this version first", code="signoff_required"
+                "XXA compliance reviewer must sign off this version firstXX", code="signoff_required"
```

```
# mutant 102
-                    "A High-severity finding is open; resolve it or accept the risk with a reason",
+                    "XXA High-severity finding is open; resolve it or accept the risk with a reasonXX",
```

```
# mutant 108
-                "from": source.value,
+                "XXfromXX": source.value,
```

```
# mutant 109
-                "to": target.value,
+                "XXtoXX": target.value,
```

```
# mutant 110
-                "version": requirement.current_version,
+                "XXversionXX": requirement.current_version,
```

```
# mutant 111
-                "accepted_risk": risk_taken,
+                "XXaccepted_riskXX": risk_taken,
```

```
# mutant 112
-            kind="state",
+            kind="XXstateXX",
```

```
# mutant 113
-            counts={"requirements_deprecated": 1} if target is RequirementState.DEPRECATED else {},
+            counts={"XXrequirements_deprecatedXX": 1} if target is RequirementState.DEPRECATED else {},
```

```
# mutant 114
-            counts={"requirements_deprecated": 1} if target is RequirementState.DEPRECATED else {},
+            counts={"requirements_deprecated": 2} if target is RequirementState.DEPRECATED else {},
```

```
# mutant 115
-            counts={"requirements_deprecated": 1} if target is RequirementState.DEPRECATED else {},
+            counts={"requirements_deprecated": 1} if target is not RequirementState.DEPRECATED else {},
```

```
# mutant 122
-        raise ConflictError("Only protected requirements need a sign-off", code="not_protected")
+        raise ConflictError("XXOnly protected requirements need a sign-offXX", code="not_protected")
```

```
# mutant 125
-            "The requirement changed since you read it; review the current text",
+            "XXThe requirement changed since you read it; review the current textXX",
```

```
# mutant 129
-    requirement.signed_off_by = ctx.user.id
+    requirement.signed_off_by = None
```

```
# mutant 130
-    requirement.signed_off_at = datetime.now(UTC)
+    requirement.signed_off_at = None
```

```
# mutant 131
-            details={"version": version},
+            details={"XXversionXX": version},
```

### survivors_app_srs_fidelity.py.diff (35 survivors)

```
# mutant 2
-MIN_FOREIGN_TEXT = 25  # shorter texts ("Log in.") would match by accident
+MIN_FOREIGN_TEXT = 26  # shorter texts ("Log in.") would match by accident
```

```
# mutant 4
-_ID = re.compile(r"\b[A-Z][A-Z0-9]*-\d+(?:\.\d+)*\b")
+_ID = re.compile(r"XX\b[A-Z][A-Z0-9]*-\d+(?:\.\d+)*\bXX")
```

```
# mutant 12
-    section_key: str | None = None
+    section_key: str | None = ""
```

```
# mutant 14
-    label: str | None = None
+    label: str | None = ""
```

```
# mutant 16
-    failures: list[Failure] = field(default_factory=list)
+    failures: list[Failure] = None
```

```
# mutant 17
-    requirements_checked: int = 0
+    requirements_checked: int = 1
```

```
# mutant 18
-    requirements_checked: int = 0
+    requirements_checked: int = None
```

```
# mutant 23
-    return " ".join(text.split())
+    return "XX XX".join(text.split())
```

```
# mutant 28
-        (item.get("label") or "Unnumbered requirement", normalise(item["body"])) for item in items
+        (item.get("label") or "XXUnnumbered requirementXX", normalise(item["body"])) for item in items
```

```
# mutant 39
-        label = ""
+        label = "XXXX"
```

```
# mutant 40
-        label = ""
+        label = None
```

```
# mutant 50
-                label = ""
+                label = None
```

```
# mutant 57
-                label = heading.group(1) if heading and block.kind == "paragraph" else ""
+                label = heading.group(1) if heading and block.kind == "paragraph" else "XXXX"
```

```
# mutant 59
-        whole[section.key] = normalise(" ".join(unchecked))
+        whole[section.key] = normalise("XX XX".join(unchecked))
```

```
# mutant 67
-        if (label, body) in expected or (not label and body in approved_text):
+        if (label, body) in expected or (not label and body not in approved_text):
```

```
# mutant 79
-    baseline_ids = {i["label"] for i in items if i.get("label")}
+    baseline_ids = {i["label"] for i in items if i.get("XXlabelXX")}
```

```
# mutant 87
-        if len(text) < MIN_FOREIGN_TEXT:
+        if len(text) <= MIN_FOREIGN_TEXT:
```

```
# mutant 90
-                label = requirement.source_req_id or f"requirement {str(requirement.id)[:8]}"
+                label = requirement.source_req_id or f"requirement {str(requirement.id)[:9]}"
```

```
# mutant 91
-                label = requirement.source_req_id or f"requirement {str(requirement.id)[:8]}"
+                label = requirement.source_req_id or f"XXrequirement {str(requirement.id)[:8]}XX"
```

```
# mutant 94
-                state = requirement.state.value.replace("_", " ")
+                state = requirement.state.value.replace("XX_XX", " ")
```

```
# mutant 95
-                state = requirement.state.value.replace("_", " ")
+                state = requirement.state.value.replace("_", "XX XX")
```

```
# mutant 97
-                        "not_baseline",
+                        "XXnot_baselineXX",
```

```
# mutant 98
-                        f"Section {key.split('_', 1)[0]} contains the text of {label}, "
+                        f"Section {key.split('XX_XX', 1)[0]} contains the text of {label}, "
```

```
# mutant 99
-                        f"Section {key.split('_', 1)[0]} contains the text of {label}, "
+                        f"Section {key.split('_', 2)[0]} contains the text of {label}, "
```

```
# mutant 100
-                        f"Section {key.split('_', 1)[0]} contains the text of {label}, "
+                        f"Section {key.split('_', 1)[1]} contains the text of {label}, "
```

```
# mutant 101
-                        f"Section {key.split('_', 1)[0]} contains the text of {label}, "
+                        f"XXSection {key.split('_', 1)[0]} contains the text of {label}, XX"
```

```
# mutant 102
-                        f"which is {state} and not in the baseline",
+                        f"XXwhich is {state} and not in the baselineXX",
```

```
# mutant 110
-                        "normative",
+                        "XXnormativeXX",
```

```
# mutant 111
-                        f"Section {section.key.split('_', 1)[0]} contains a "
+                        f"Section {section.key.split('XX_XX', 1)[0]} contains a "
```

```
# mutant 112
-                        f"Section {section.key.split('_', 1)[0]} contains a "
+                        f"Section {section.key.split('_', 2)[0]} contains a "
```

```
# mutant 113
-                        f"Section {section.key.split('_', 1)[0]} contains a "
+                        f"Section {section.key.split('_', 1)[1]} contains a "
```

```
# mutant 114
-                        f"Section {section.key.split('_', 1)[0]} contains a "
+                        f"XXSection {section.key.split('_', 1)[0]} contains a XX"
```

```
# mutant 116
-                        f"'{word.group(1).lower()}' sentence that is not "
+                        f"XX'{word.group(1).lower()}' sentence that is not XX"
```

```
# mutant 117
-                        f'a baseline requirement: "{sentence.strip()[:100]}"',
+                        f'a baseline requirement: "{sentence.strip()[:101]}"',
```

```
# mutant 118
-                        f'a baseline requirement: "{sentence.strip()[:100]}"',
+                        f'XXa baseline requirement: "{sentence.strip()[:100]}"XX',
```

## Appendix — Diagram Sources (Mermaid)

Each figure above is generated from the Mermaid source below. Paste a source into any Mermaid renderer (e.g. GitHub Markdown, mermaid.live, `mmdc`) to edit and re-render it.

#### Figure 1: Backend mutation score per module (mutmut 2.5.1, 30 Nov – 1 Dec 2026)

```mermaid
xychart-beta horizontal
  title "Backend mutation score (%)"
  x-axis ["consequences/risk", "consequences/delta", "segmentation/rules", "core/security", "services/decision_rules", "lint/engine", "classification/prompting", "srs/fidelity", "services/lifecycle", "services/agreement"]
  y-axis "Score %" 0 --> 100
  bar [86.5, 86.5, 86.1, 81.0, 77.9, 76.8, 73.7, 69.8, 63.0, 57.4]
```

#### Figure 2: Frontend mutation score per file (Stryker 8.7.1)

```mermaid
xychart-beta horizontal
  title "Frontend mutation score (%)"
  x-axis ["channels/mentions", "composer/ears", "composer/authoring", "map/history", "members/decisionRules", "app/usePermissions", "findings/suggestions", "analytics/changes", "channels/runs"]
  y-axis "Score %" 0 --> 100
  bar [91.67, 87.23, 86.05, 85.48, 84.91, 71.79, 69.39, 67.01, 66.67]
```
