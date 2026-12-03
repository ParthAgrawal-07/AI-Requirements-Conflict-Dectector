> Converted from the final-submission document `5_10_NonFunctional_Testing.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**Non-Functional Testing**

Performance and load, security, accessibility, reliability, and AI accuracy — what was measured, how, and what was not measured

| **Field** | **Value** |
|---|---|
| Document | 10 — Non-Functional Testing |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | load/reports/cp2.md (k6), evidence/load/ (re-run on 9018402), evidence/nfr03_dashboard_timing.md, evidence/tls_scan_*, evidence/uptime_log.csv, eval/reports/{s6_live_classification,accuracy_hybrid}.md (6e73ffc tree), eval/reports/{s2,cp2,s6_rule_tuning,final}.md, backend/tests (security, permissions, realtime), e2e/a11y.spec.ts, docs/engineering/test-plan.md, .github/workflows on main @ 57d7906 (29 Nov 2026) |

## 1. Summary

| **Area** | **NFRs** | **Method** | **Result on** `main` |
|---|---|---|---|
| Performance and load | NFR-24, 25, 26, 32, 33, 02 | k6 0.54 load scripts (`load/`), headless Chromium profile | 5 of 5 targets met (rules-only, no model key); the concurrent 500-node **snapshot misses NFR-02** (p95 6.2–6.7 s after the code review, target 2 s). **Re-run on 9018402 (2 Dec, after the snapshot):** every target met and 50 maps opening at once now p95 1.24 s; only the reconnect storm still misses NFR-02 (p95 5.59 s). NFR-03 on the live site: warm 6 of 6 under 3 s, cold 1 of 6 |
| Security | NFR-10, 11, 12, 13, 27, 28, 35 | Permission-matrix tests, tenant-isolation tests, join-code abuse tests, rate-limit tests, dependency audit | Passing (login rate limit added by PR #125). Live site: TLS scan **A+**, smoke test 9 of 9. Gaps: **upload is not rate-limited**; **HSTS not sent**; `pip-audit` only warns |
| Accessibility | NFR-29 | Role-, label- and keyboard-based component tests; Playwright + axe-core on 14 core screens and the sign-in pages (`e2e/a11y.spec.ts`, PR #130); manual WCAG 2.1 AA audit | axe: no WCAG 2.0/2.1 A or AA violation, green in CI; keyboard checks pass. Manual audit not done |
| Reliability | NFR-07, 08, 09, 27, 28 | Fault-injection unit and integration tests (LLM failure, Redis outage, queue outage, crashed task) | Passing. Uptime log of the live site, 2 Dec: 60 of 61 probes answered. Backups (NFR-09) are not implemented |
| AI accuracy | NFR-05, 21, 22, 36, 37, 39 | Labelled benchmark v2 + `eval/` harness | Extraction, candidate recall, rule-layer recall and SRS fidelity measured (`eval/reports/final.md`). **Live-model precision/recall measured by the team (Groq, 7–23 Nov) and merged after the snapshot** (§6.4): recall 0.89, strict precision 0.75 in the final configuration; Dependent weak; confidence not calibrated |

## 2. Performance and Load Testing

### 2.1 Set-up (from `load/reports/cp2.md`)

| **Item** | **Value** |
|---|---|
| Tool | k6 0.54; scripts `load/messages.js`, `analysis.js`, `checks.js`, `map.js`, shared `lib.js` |
| Hardware | One laptop: Intel Core i5-1135G7, 8 GB RAM; Docker with 8 CPUs and 3.9 GB |
| Stack | Uvicorn with 2 workers; one Celery worker (concurrency 4); PostgreSQL 16 + pgvector; Redis 7; k6 on the same host (one clock) |
| Data | "Load test (500)" project: **500 requirements** in 50 subjects of 10, giving **2,250 rule edges** (above NFR-33's 2,000) |
| Mode | **Rules-only, no LLM key.** Embeddings, candidate pairs, rule checks, consequence checks and graph deltas are real. AI classification, AI narratives and suggestions are absent |
| When | Sprint 5, Checkpoint 2 |

### 2.2 Results

| **NFR** | **Load** | **Target** | **Measured** | **Verdict** |
|---|---|---|---|---|
| NFR-24 messages | 50 members on #general, 7 senders, one message each per 4 s, 2 min | p95 < 1 s to every member | **p95 28 ms** (max 56 ms) over 12,600 deliveries; 0 lost, 0 errors | ✅ |
| NFR-25 result card | 500 requirements; 20 members, 7 posting every 10 s, 3 min | 90% within 60 s | **p90 1.6 s** (max 2.5 s); 0 lost (rules-only) | ✅ |
| NFR-26 consequence report | 7 proposers, a change request every 15 s each, 3 min | 90% within 90 s | **p90 0.96 s** (max 2.3 s); 0 lost (no AI narrative) | ✅ |
| NFR-32 live map | 50 open maps of the 500-node project, 7 posting every 15 s, 3 min | p95 < 2 s | **p95 34 ms** publish → every open map; poster's own map p95 288 ms; 0 lost | ✅ |
| NFR-33 map size (browser) | 500 nodes, 2,250 edges; production build; headless Chromium 1440×900; pan and zoom ~8 s; 3 runs | no frame > 100 ms | **0 of 1,031 frames over 100 ms**; max 50 ms, p95 17 ms | ✅ |
| NFR-02 snapshot, 50 maps opening at once | each viewer `GET /graph` once | 2 s | p95 16.0 s (0.4 s alone); **after code review 6.2–6.7 s** | ❌ |
| Stress: every map reloads every 30 s | NFR-32 load plus a full snapshot per viewer every 30 s | NFR-32 | before: delta p95 3.7 s, 4 lost; **after review: delta p95 0.39–0.64 s, 0 lost** (snapshot p95 5.6–13.1 s) | NFR-32 ✅ after review |


Figure 1: Load test — target vs measured latency in seconds (measured bars are barely visible because they are far below target)

Light bars are the targets and dark bars are the measured values. Every measured value is far below its target.

### 2.3 Defects found by load testing and fixed

| **#** | **Symptom** | **Cause** | **Fix** | **Regression test** |
|---|---|---|---|---|
| 1 | Worker task died with `UniqueViolation` | Two runs inserted the same candidate pair | `ON CONFLICT DO NOTHING` (`app/embeddings/candidates.py`) | test_two_runs_at_once_share_one_pair |
| 2 | 2,249 of 2,250 rule edges | Same race in `rule_checker._pair` rolled back a whole run's findings | Same fix (`app/search/rule_checker.py`) | test_two_runs_checking_one_pair_at_once_share_it |
| 3 | HTTP 500 on 4 of 22 messages with 50 sockets | Each socket held a pooled DB connection until it closed | Gateway ends its transaction after auth and after each subscription | test_an_idle_socket_does_not_hold_a_database_transaction |

After the Sprint 0–5 code review, one 500-node snapshot dropped from 375–450 ms to **45–60 ms** (edges) and from 80–110 ms to **6 ms** (encoding). Rule checks of a 200-requirement document dropped from 62.0 s to **22.7 s**, because filters now say `NOT is_stale` and so match the partial index.

### 2.4 Not measured

| **Item** | **Why** | **Status** |
|---|---|---|
| AI latency inside NFR-25 and NFR-26 | No model key on the load stack | Not measured |
| NFR-01 (full SRS analysis < 5 min with LLM) | Timed **rules-only** on 60 requirements (§2.5): analysis finished at 16.6 s. With a model and 150–300 requirements | Not measured |
| NFR-03 (dashboard < 3 s) | Measured on the live site (§2.6) | Warm ✅ · cold ❌ |
| NFR-34 (lint < 300 ms) | Lint runs in the browser; unit test asserts < 0.3 s on the server (`tests/lint/test_engine.py::test_lint_never_blocks_and_is_fast`) | ✅ (unit level) |
| NFR-38 (SRS draft < 5 min) | Timed **rules-only** (§2.5): draft ready in 1.01 s with `llm_calls = 0`. The ~12 narrative-section model calls were not made | Not measured with a model |
| NFR-32 live-map freshness under a moving load (`load/map_freshness.js`, PR #127) | Run on `9018402` with a one-line fix (§2.5) | ✅ p95 0.94 s |
| Remote client over a real network | k6, API and browser shared one host | Not run on the Azure VM |
| Clean re-run of the "after review" k6 figures | Re-run on `9018402`, one script at a time on a fresh database (§2.5) | ✅ done |

**Reproduce (cp2):** `docker compose up -d && docker compose exec backend python -m app.cli seed-demo`, then `k6 run load/map.js`, `load/analysis.js`, `load/checks.js`, `load/messages.js`, and `k6 run -e RELOAD_EVERY_S=30 load/map.js` for the stress case.

### 2.5 Re-run after the snapshot (`main` at `9018402`, 2 Dec 2026)

From `evidence/load/load_test_summary.md`. A clean checkout of `9018402` (#138, which adds snapshot caching), local stack on a Windows 11 laptop with 8 GB RAM (Docker VM 3.65 GiB), uvicorn with 2 workers, one Celery worker, k6 0.54.0 on the same Docker network. **Rules-only:** no model key, so no Gemini or Groq call. Login limits were raised to 1000/min so k6 could sign in its users. One run of each script, so read the numbers as indicative, not as the Azure VM's capacity.

| **NFR** | **Load** | **Target** | **cp2 (Sprint 5)** | 9018402 | **Verdict** |
|---|---|---|---|---|---|
| NFR-24 messages | 50 members, 7 senders, 2 min | p95 < 1 s | p95 28 ms | **p95 27 ms** over 12,545 deliveries; 0 lost; 1 POST with no response | ✅ |
| NFR-25 result card | 500 requirements, 20 members, 3 min | 90% < 60 s | p90 1.6 s | **p90 6.37 s**; 0 lost | ✅ |
| NFR-26 consequence report | 500 requirements, 7 proposers, 3 min | 90% < 90 s | p90 0.96 s | **p90 3.32 s**; 0 lost | ✅ |
| NFR-32 live map | 50 open maps of 500 nodes, 3 min | p95 < 2 s | p95 34 ms | **delta p95 58 ms**; poster's own map p95 514 ms | ✅ |
| NFR-02 snapshot, 50 maps opening at once | `GET /graph` per viewer | 2 s | p95 16.0 s | **p95 1.24 s** | ✅ |
| Stress: every map reloads every 30 s | NFR-32 load + a snapshot per viewer every 30 s | NFR-32 / NFR-02 | delta p95 3.7 s, 4 lost; snapshot p95 19.4 s | **delta p95 1.11 s, 0 lost**; **snapshot p95 5.59 s** | NFR-32 ✅ · NFR-02 ❌ |
| NFR-32 map freshness (`map_freshness.js`) | 20 maps of the 60-requirement Demo Project, each moving a node every 3 s, 2 min | p95 < 2 s, 0 lost | not run | **p95 0.94 s**; 19,600 deltas; 0 lost | ✅ |

**Rules-only timings of NFR-01 and NFR-38** (one run each, 60 requirements, no model; so these are **not** the NFRs as written):

|  | **What was timed** | **Result** |
|---|---|---|
| NFR-01 | Upload `eval/benchmark_v2/srs_planted.docx` and wait until every analysis run has finished | Upload answered in 1.1 s; document done at 12.9 s; **analysis finished at 16.6 s**; 5 rule findings |
| NFR-38 | Generate the updated SRS from the same requirements as a baseline | **Draft ready in 1.01 s**: 15 sections (11 template, 4 system), `llm_calls = 0` |

**Findings of the re-run.**

- **Snapshot cache (#138) fixes the main cp2 failure:** 50 maps opening at once dropped from 16.0 s to 1.24 s. The reconnect storm still misses NFR-02.
- **load/map_freshness.js fails on the current API** (`TypeError: Object has no member 'find'`): `GET /workspaces/{id}/projects` returns a page (`{items: …}`), not an array. It was run with a one-line fix (`evidence/load/map_freshness_patched/patch.diff`); the repo file still needs it.
- **Uvicorn health check.** With uvicorn's default 5 s worker health check, an API worker was restarted 7 times under the seeding burst, so the first attempts failed in setup. Raising it to 60 s removed the restarts. Production runs one uvicorn process, where the same stall would delay requests rather than drop them.
- The result card and consequence report are slower than in cp2 but well inside their targets; the cause was not investigated.

### 2.6 NFR-03 dashboard on the live site (2 Dec 2026)

From `evidence/nfr03_dashboard_timing.md`. Site running `main` at `9018402`; the project's Insights dashboard (US-13); headless Chromium (Playwright 1.48.2) signed in as a real member, on one home broadband connection in India; timer from navigation to the first result tile visible (all 7 tiles rendered each time). Scripts `evidence/nfr03.cjs`, `nfr03_warm.cjs`.

| **Run** | **Cold cache (fresh context, downloads the app bundle)** | **Warm cache (app already cached)** |
|---|---|---|
| 1 | 3,005 ms | 971 ms |
| 2 | 2,669 ms | 482 ms |
| 3 | 3,169 ms | 453 ms |
| 4 | 3,576 ms | 326 ms |
| 5 | 3,358 ms | 468 ms |
| 6 | 5,706 ms | 495 ms |
| **Median** | **3,264 ms** | **475 ms** |
| Within 3 s | **1 of 6** ❌ | **6 of 6** ✅ |

**Result.** A returning user (warm cache) gets the dashboard in under 3 s every time. A first visit with an empty cache **does not meet NFR-03** (5 of 6 runs took 3.0–5.7 s). An earlier attempt did not render within 30 s on its first cold load and was stopped; the cause was not investigated. Throttled networks, other locations and a larger sample were not measured.

## 3. Security Testing

### 3.1 Test cases

| **ID** | **NFR** | **Threat** | **Test** | **Result** |
|---|---|---|---|---|
| SEC-01 | NFR-11 | Privilege escalation via any route | Every permission × 9 default roles × every guarded route (`tests/permissions/test_matrix.py`) | Pass |
| SEC-02 | NFR-11 | A route added without a check | `tests/api/test_access_invariants.py`: every route declares its access | Pass |
| SEC-03 | NFR-11 | Cross-tenant reads (IDOR) | 404 for another workspace's resource on every resource type (`…_another_workspace…_404` tests across `tests/api`) | Pass |
| SEC-04 | NFR-27 | Removed member keeps access | Socket closed and next request 404 (`test_members.py::test_the_removed_members_socket_closes`, `tests/realtime/test_gateway.py::test_revoking_the_membership_closes_the_socket`) | Pass |
| SEC-05 | NFR-27 | Socket sees another project's events | `test_events_of_another_project_in_the_same_workspace_are_not_forwarded`, `test_subscribing_to_another_workspace_is_refused_like_an_unknown_id` | Pass |
| SEC-06 | NFR-35 | Join-code guessing | Cut off after 10 attempts per window; a valid code after the limit is refused; limits hold across users from one address (`tests/security/test_join_codes.py`) | Pass |
| SEC-07 | NFR-35 | Code enumeration via error messages | Expiry, use limit and revocation give one identical answer; sign-up refusals byte-identical (`test_sign_up_refusals_are_byte_identical_for_every_kind_of_bad_code`) | Pass |
| SEC-08 | NFR-12, NFR-35 | Stolen database reveals codes | `test_the_database_holds_no_usable_code` (HMAC hashes only) | Pass |
| SEC-09 | NFR-28 | Sign-up abuse | 6th attempt per minute is 429; forged `X-Forwarded-For` cannot buy a fresh budget (`tests/api/test_signup.py`) | Pass |
| SEC-10 | NFR-28 | Message, pre-flight, post flooding | `test_posting_is_rate_limited`, `test_preflight_is_rate_limited`; `tests/security/test_rate_limits.py::test_a_flood_is_cut_off_at_exactly_the_limit`, `test_posting_through_every_door_shares_one_message_allowance`, `test_a_full_bucket_answers_429_stores_nothing_and_never_calls_the_model` | Pass |
| SEC-11 | NFR-35 | Password guessing on login | 10 attempts/min per e-mail, 30 per address (PR #125): `tests/api/test_auth.py::TestLoginRateLimit::test_a_correct_password_past_the_e_mail_limit_is_refused`, `test_the_e_mail_limit_ignores_case_and_spacing`, `test_other_accounts_are_unaffected_by_one_accounts_limit`, `test_one_address_spraying_many_accounts_is_limited` | Pass |
| SEC-12 | — | Token forgery / misuse | Malformed, expired, wrong-secret tokens 401; access token not accepted as refresh and vice versa; deactivation revokes tokens (`tests/api/test_auth.py`, `test_auth_refresh.py`) | Pass |
| SEC-13 | — | Refresh-token theft | Replay revokes the whole session; CSRF header required on cookie routes | Pass |
| SEC-14 | — | Malicious upload | Renamed executables, wrong magic bytes, oversize and chunked bodies refused before touching disk or DB (`test_documents_upload.py`, `test_body_limit.py`) | Pass |
| SEC-15 | — | Stored XSS in chat | HTML stored and rendered as plain text (`test_messages.py::test_html_is_stored_as_plain_text`; frontend renders bodies as text) | Pass |
| SEC-16 | — | Error-message leaks | Unhandled exception gives a generic 500 without details; request id sanitised (`test_auth.py::test_unhandled_exception_returns_generic_500_without_leaking_details`) | Pass |
| SEC-17 | CR-04 | Requirement text in logs or notifications | `test_upload_is_audited_with_identifiers_only`, `test_message_text_never_reaches_the_payload`, `test_a_storage_error_never_logs_the_proposal` | Pass |
| SEC-18 | — | Prompt injection in posts and drafts | `tests/security/test_injection.py` (PR #109): requirement text stays inside its data tag in pair and single prompts; a reply that obeys an injection fails validation; a hostile post is stored verbatim and changes nothing else; markup printed as text in the PDF; the audit CSV never starts a cell with a formula | Pass |
| SEC-19 | — | Vulnerable dependencies | `pip-audit` step in Backend CI | Runs on every push, **non-blocking** (a finding only raises a warning) |
| SEC-20 | NFR-10 | Plain-text traffic and weak TLS | testssl.sh 3.2 against the live site, 2 Dec 2026 (`evidence/tls_scan_summary.md`, `tls_scan_testssl.txt`) | **Pass, grade A+**: TLS 1.2 and 1.3 only (SSLv2/3, TLS 1.0/1.1 not offered); Let's Encrypt ECDSA certificate, chain OK, renewed automatically; not vulnerable to Heartbleed, CCS, Ticketbleed, renegotiation, CRIME, POODLE, SWEET32, FREAK, DROWN, LOGJAM, BEAST, LUCKY13, Winshock; no downgrade |
| SEC-26 | NFR-10 | Downgrade to HTTP on a later visit | `Strict-Transport-Security` header | **Gap: HSTS not sent.** Fix: `header Strict-Transport-Security "max-age=31536000"` in the `Caddyfile` |
| SEC-27 | — | BREACH (compression side channel) | testssl.sh BREACH check | Flagged "potentially not OK" because responses are gzipped. Only `/` was tested, the static app shell with no secrets; consider turning compression off for API responses that carry tokens |
| SEC-24 | NFR-10 | API documentation and schema exposed in production | `/docs` and `/openapi.json` must answer 404 in production: `e2e/smoke.spec.ts` › production hides the API docs and schema (E2E-08) | **Pass on the live site**, 2 Dec 2026 |
| SEC-25 | NFR-11 | Information leakage from the live API | No token → 401 in the standard error shape with `nosniff`, a request id and no stack trace; a wrong password gets the same message for known and unknown e-mails (E2E-06, E2E-07) | **Pass on the live site**, 2 Dec 2026 |
| SEC-21 | NFR-11 | Tenant isolation on every route | `tests/security/test_isolation.py::test_an_outsider_gets_404_from_every_tenant_route`, `test_every_path_parameter_is_filled_with_a_real_resource`, `test_a_404_says_nothing_about_whether_the_resource_exists`; `tests/realtime/test_cp1_isolation.py::test_map_deltas_and_cards_stay_in_their_workspace` | Pass |
| SEC-22 | — | Merge-rule abuse | `tests/security/test_merge_rules.py`: no role approves its own change; merge permission never bypasses the rules; a protected change needs a compliance approval; two competing merges, only one lands | Pass |
| SEC-23 | — | Upload flooding | No rate limit on upload (`project-status.md` §3); body-size guard only | **Gap** |

### 3.2 Open security work

- **Upload is not rate-limited** (SEC-23); only the 25 MB body-size guard applies.
- **HSTS is not sent** by the live site (SEC-26), although the TLS scan grades it A+.
- **pip-audit is non-blocking** (SEC-19): a vulnerable dependency only raises a warning in CI.
- **SECURITY.md and a code-review audit:** still open PRs #117 and #115.

## 4. Accessibility Testing (NFR-29, WCAG 2.1 AA)

| **Check** | **How** | **Evidence** | **Result** |
|---|---|---|---|
| Every control reachable and named | Tests find controls by accessible role and name (`getByRole`, `getByLabelText`), which fails if a control has no accessible name | All 28 frontend test files | Pass |
| Keyboard operation | Drawer closes on Escape and traps focus; tabs move with arrow keys; messages sent and mentions picked with the keyboard alone | `components.test.tsx`, `requirements.test.tsx`, `channels.test.tsx` | Pass |
| Not colour alone | Statuses shown with icon and word; map nodes use colour, shape and label; legend | `change-requests.test.tsx` ("each check with an icon and a word"); `features/map/Legend.tsx` | Pass |
| State announced | Watch toggle announces its pressed state (`aria-pressed`) | discussion.test.tsx | Pass |
| ARIA usage | 168 `aria-*` attributes across `frontend/src/**/*.tsx` | code | — |
| Automated axe scan of core flows | Playwright + `@axe-core/playwright`, WCAG 2.0/2.1 A and AA rules, on the sign-in, sign-up and join pages, 14 core screens (incl. Updated SRS, AI feedback, Compliance), the inbox and members pages; the accepted-violations list is empty | `e2e/a11y.spec.ts` (PR #130), E2E workflow green on `main` | Pass |
| Keyboard flows end to end | Sign-in without a mouse; map table view and requirement drawer; time slider with arrow keys | e2e/a11y.spec.ts | Pass |
| Manual WCAG 2.1 AA audit (contrast, zoom 200%, screen reader) | Checklist per core flow | — | Not measured |

## 5. Reliability Testing

| **ID** | **NFR** | **Fault injected** | **Expected** | **Test** | **Result** |
|---|---|---|---|---|---|
| REL-01 | NFR-07 | LLM returns invalid output 3 times | Re-asked up to 3 times, then pair `failed`, never dropped | tests/classification/test_detection.py::test_a_pair_that_never_validates_is_recorded_as_failed_not_dropped | Pass |
| REL-02 | NFR-07 | Primary LLM provider unavailable | Falls back to Groq; a refusal does not switch | test_llm_client.py::test_fallback_transport_switches_to_backup_on_unavailable | Pass |
| REL-03 | NFR-28 | LLM budget exhausted | Run parks once as `waiting_budget` and resumes when budget returns | test_requirement_runs.py::test_an_exhausted_budget_parks_the_run_once_and_it_resumes_when_budget_returns | Pass |
| REL-04 | NFR-07 | Task delivered twice / stale copy | Starts once; claimed once | `test_a_run_delivered_twice_starts_once`, `test_a_resumed_run_is_claimed_once_even_from_a_stale_copy` | Pass |
| REL-05 | NFR-07 | Queue (broker) down during upload | 503 `queue_unavailable`; no orphan row or file | test_documents_upload.py::test_queue_outage_returns_503_and_leaves_no_orphan | Pass |
| REL-06 | NFR-07 | Disk write fails | Nothing left behind | test_a_failing_disk_write_leaves_nothing_behind | Pass |
| REL-07 | — | Redis down: sessions | Refresh fails closed with 503; logout still works | `test_sessions.py::test_a_redis_outage_is_a_503_not_a_crash`, `test_logout_survives_a_redis_outage` | Pass |
| REL-08 | — | Redis down: rate limiter / budget | Sign-up still works and is still limited (in-memory fallback); budget lets the call through | `test_sign_up_still_works_and_is_still_limited_when_redis_is_down`; `test_budget_guard.py::test_a_redis_outage_lets_the_call_through` | Pass |
| REL-09 | — | Redis down on WebSocket subscribe | Reported, not fatal | tests/realtime/test_gateway.py::test_a_redis_outage_on_subscribe_is_reported_not_fatal | Pass |
| REL-10 | — | Socket lost / revision gap | Client reconnects with backoff, re-subscribes, re-syncs by REST; map re-fetches on a gap | `frontend/tests/socket.test.ts`, `map.test.tsx` | Pass |
| REL-11 | NFR-08 | Service health | `/health` and `/health/ready` (DB + Redis); deploy job waits for ready | `tests/test_health.py`; `deploy-azure.yml` | Pass |
| REL-13 | NFR-08 | Uptime of the live site | `/health` and `/health/ready` probed every 5 min (`evidence/uptime_log.csv`) | 2 Dec 2026, 09:14–14:16 UTC (5 h): **60 of 61** probes of each endpoint answered 200; one probe of both at 11:50 UTC got no response (`000` after 11 s). Median response 0.25 s (`/health`) and 0.20 s (`/health/ready`). A longer window was not measured |  |
| REL-12 | NFR-09 | Backup and restore | Automated backups and a documented restore procedure | Not implemented (`devops-guide.md`: "not yet implemented") | **Gap** |

## 6. AI Accuracy Testing

### 6.1 Candidate recall (NFR-05, ADR-30) — `eval/reports/s2.md`

Planted SRS: 60 requirements, 1,770 possible pairs, 20 labelled issue pairs.

| **Similarity threshold** | **Candidate pairs (LLM calls)** | **Recall, all 20** | **Conflicting (8)** | **Duplicate (6)** | **Dependent (6)** |
|---|---|---|---|---|---|
| 0.75 | 30 | 50% | 2 | 6 | 2 |
| 0.70 | 42 | 70% | 4 | 6 | 4 |
| 0.65 | 65 | 80% | 5 | 6 | 5 |
| 0.60 | 91 | 85% | 6 | 6 | 5 |
| 0.55 | 167 | 85% | 6 | 6 | 5 |
| 0.50 | 264 | 90% | 7 | 6 | 5 |

**NFR-05 (≥ 70% fewer LLM calls than all pairs).** At the default 0.75 the pre-filter sends 30 of 1,770 pairs (98.3% fewer). At 0.60 the pre-filter sends 91 of 1,770 pairs, a **94.9% reduction**. Both are well above the 70% target. The cost of that saving is lower recall, which is why the rule checks exist.

**Final report, document vs post style** (`eval/reports/final.md` §2, threshold 0.75, top-k 10, embedder `all-MiniLM-L6-v2`):

|  | **Document style** | **Post style** |
|---|---|---|
| Labelled pair issues | 20 | 37 |
| Became candidates | 10 (**50.0%**) | 18 (**48.6%**) |
| Conflicting | 2 / 8 | 10 / 17 |
| Duplicate | 6 / 6 | 8 / 12 |
| Dependent | 2 / 6 | 0 / 8 |

### 6.2 Recall by layer (NFR-37) — `eval/reports/cp2.md`, `s6_rule_tuning.md` and `final.md`

| **Set** | **Measure** | **CP2** | **Final (Sprint 6 rule tuning, #110/#113)** |
|---|---|---|---|
| Reworded set (component D) | Rule-labelled conflicts caught | 12 / 12 (of 15 conflicts; 9 below the similarity threshold, rules catch 6 of those) | **16 / 16** (4 new dev rows) |
| Reworded set | False positives on look-alikes | 0 / 3 | **0 / 5** |
| Reworded set | Held-out conflicts caught (never tuned on) | 4 / 5 | 4 / 5 (BT-15 missed) |
| Planted SRS | Labelled conflicts caught by rules | 2 / 8 | **5 / 8** |
| Planted SRS | Rule hits on unlabelled pairs (of 1,770) | 0 | 0 |

**Combined reach on the planted conflicts** (a candidate the AI is asked about, or a rule hit): **5 of 8**, up from 2 of 8 at CP2. The three left are semantic and below the threshold. `tests/integration/test_recall_layers.py` re-runs the reworded set through the database path in CI (it was skipped in the 30 Nov coverage run because `eval/` was not mounted).

### 6.3 Updated-SRS fidelity and change log (DR-25, FR-95) — `eval/reports/final.md` §5–§6

| **Check** | **Result** |
|---|---|
| Published v1.0 of the 60 approved planted requirements: every requirement exactly once and verbatim, in Markdown and in DOCX | ✅ 60 / 60 |
| A Proposed requirement's text and ID appear nowhere | ✅ |
| A narrative copying Proposed text (`not_baseline`), a "must" without a baseline ID (`normative`), a requirement quoted twice (`duplicated`) | ✅ all three caught |
| Change-log sentences match every `graph.delta`; no sentence contains requirement text | ✅ |

### 6.4 Live-model classification (measured by the team, merged after the snapshot)

These reports use the real model. They were run by the team on 7–23 Nov 2026 and merged to `main` on 2 Dec (#144, #151, #152), after the snapshot. **No new model calls were made for this submission.** Model: Groq `openai/gpt-oss-120b` (Gemini's free tier ran out of requests within minutes). Data: benchmark v2, planted SRS (60 requirements) and 40 posts, dev and held-out splits.

**(a) First live run, prompts v2: the closest to the snapshot's configuration** (`eval/reports/s6_live_classification.md`; threshold 0.70, while the snapshot's default is 0.75):

| **Category** | **(A) Document P / R / F1** | **(B) Posts P / R / F1** |
|---|---|---|
| Conflicting | 1.00 / 0.50 / 0.67 (4 of 8) | 0.92 / 0.71 / 0.80 (12 of 17) |
| Duplicate | 1.00 / 0.83 / 0.91 (5 of 6) | 1.00 / 0.67 / 0.80 (8 of 12) |
| Dependent | 0.60 / 0.50 / 0.55 (3 of 6) | 0.50 / 0.12 / 0.20 (1 of 8) |
| Ambiguous | 0.36 / 1.00 / 0.53 (14 false positives) | 0.38 / 1.00 / 0.55 (10 false positives) |
| Incomplete | 0.30 / 0.50 / 0.37 | 0.29 / 0.40 / 0.33 |
| Candidate recall (pre-filter) | 0.70 | 0.65 |
| LLM calls | 102 | 71 |

Every conflict that became a candidate was classified correctly; all missed conflicts were missed by the pre-filter. The single-requirement checks were too eager (Ambiguous given to defined technical terms).

**(b) Final configuration, after the snapshot** (`eval/reports/accuracy_hybrid.md` §6): hybrid candidates (ADR-35), group prompt v3 with pair sections v6 and a Dependent gate, single prompt v3, rule checks; strict labels, end to end; held-out read once after every choice was made on dev:

| **Category** | **dev P / R / F1** | **held-out P / R / F1** |
|---|---|---|
| Conflicting | 0.79 / **1.00** / 0.88 | 0.71 / **1.00** / 0.83 |
| Duplicate | 1.00 / 0.79 / 0.88 | 1.00 / **1.00** / 1.00 |
| Dependent | 0.50 / 0.50 / 0.50 | 0.43 / 0.75 / 0.55 |
| Ambiguous | 0.91 / **1.00** / 0.95 | 0.80 / **1.00** / 0.89 |
| Incomplete | 0.82 / **1.00** / 0.90 | 0.33 / **1.00** / 0.50 |

| **All five categories, both splits (micro)** | **Before (similarity, group v1)** | **Final** |
|---|---|---|
| Labelled issues found (recall) | 65 / 82 = 0.79 | **73 / 82 = 0.89** |
| Precision, strict | 0.81 | **0.75** |
| Decisions right (pairs) | — | 0.92 dev · 0.95 held-out |

**Reading the results.** Recall is 1.00 for Conflicting, Ambiguous and Incomplete on both splits. Precision is not at the 95% goal, and **Dependent is weak** (about 0.5). Part of the strict "false positives" are pairs the labels never covered (the report lists them for adjudication), and part are real model errors. The labelled set is small: one pair moves a category by 5–25 points. These figures describe the configuration after the snapshot; the snapshot `57d7906` itself (threshold 0.75, prompts v2, no hybrid candidates) was not scored as a whole.

**Confidence calibration (NFR-22): not met.** Mean confidence is 0.95 on right flags and 0.94 on wrong ones (`s6_live_classification.md`), so the confidence threshold cannot separate them.

**Still not measured**

| **Measure** | **NFR** | **Status** |
|---|---|---|
| With vs without the context pack | NFR-39 | Not measured (`cp1.md` plans it; never run live) |
| Suggestion outcome distribution and 30 expert-rated suggestions | NFR-36 | Not measured: needs human raters (`eval/suggestion_rating.py` ready) |
| Gemini (the primary provider) | NFR-21 | Not measured: every live run used Groq |
| Exploratory cross-encoder pre-filter (`nli_cross_encoder.md`, `nli_budget_sim.md`) | — | Evaluated only; the app does not use it |

**Embedder note.** The accuracy reports used `all-MiniLM-L6-v2` (`--embedder minilm`), while the product embeds with BAAI/bge-small-en-v1.5 (ADR-31). The candidate-recall figures should be re-measured with the production embedder; this was not done. At the snapshot the project default similarity threshold is **0.75** (`similarity_threshold_default` in `app/core/config.py`). S2 recommended 0.60, where candidate recall rises from 50% to 85%; this was applied after the snapshot (migration `0012c`, default 0.60 on `6e73ffc`). Thresholds are configurable per project (US-06).

## 7. NFR Verification Matrix

| **NFR** | **Topic** | **Verified by** | **Status** |
|---|---|---|---|
| NFR-01 | Full analysis < 5 min | Rules-only on 60 requirements: 16.6 s (§2.5) | Rules part ✅ · with a model not measured |
| NFR-02 | Sync API < 2 s p95 | cp2 (50 at once 6.2–6.7 s); re-run on `9018402` (50 at once 1.24 s; reconnect storm 5.59 s) | ✅ 50 at once (after the snapshot) · ❌ reconnect storm |
| NFR-03 | Dashboard < 3 s | Live site, 6 cold and 6 warm loads (§2.6) | ✅ warm (6/6) · ❌ cold (1/6) |
| NFR-04 | Separate high-priority queue | Celery `task_routes`; `test_the_task_is_named_and_routed_to_the_analysis_queue` | ✅ |
| NFR-05 | ≥ 70% fewer LLM calls | S2 candidate study | ✅ (94.9% at 0.60) |
| NFR-07 | Retries and failure handling | REL-01 to REL-09 | ✅ |
| NFR-08 | Health / uptime | REL-11, REL-13 | ✅ health · 60 of 61 probes in 5 h |
| NFR-09 | Backups | — | ❌ not implemented |
| NFR-10 | TLS | SEC-20, SEC-26 | ✅ A+ · HSTS missing |
| NFR-11 | Access control per request and socket | SEC-01 to SEC-05 | ✅ |
| NFR-12 | Secrets and hashed codes | SEC-08; `SecretStr`; start-up refuses weak production secrets | ✅ |
| NFR-13 | Audit of protected access | `test_lifecycle.py::test_get_audits_only_protected_requirement_reads`; `test_findings.py::test_opening_a_finding_about_a_protected_requirement_is_audited`; `test_compliance.py::test_viewing_a_protected_requirement_is_audited_once_a_minute`, `test_the_trail_exports_as_json_and_csv_is_audited_and_immutable` | ✅ |
| NFR-17 | Explainability | test_findings.py::test_a_finding_shows_confidence_explanation_evidence_and_both_requirements | ✅ |
| NFR-18 / NFR-19 | Configurable, modular | Per-project thresholds (`search/thresholds.py`), parser registry, transport adapter | ✅ by design |
| NFR-21 | Accuracy per category | §6.4 (live, after the snapshot) | Partly: recall 0.89, strict precision 0.75; Dependent ≈ 0.5 |
| NFR-22 | Confidence calibration | §6.4 | ❌ not calibrated |
| NFR-36 / 39 | Suggestions; context-pack ablation | §6.4 | Not measured |
| NFR-23 | Same containers everywhere | Compose files, CI, deploy | ✅ |
| NFR-24 / 25 / 26 / 32 / 33 | Real-time performance | §2.2 | ✅ (rules-only) |
| NFR-27 | Revocation within 5 s | SEC-04 | ✅ |
| NFR-28 | Rate limits and budget | SEC-09, SEC-10, SEC-11, REL-03 | ✅ (upload not limited, SEC-23) |
| NFR-29 | Accessibility | §4 | ✅ axe and keyboard tests · manual audit not done |
| NFR-30 | Chat text not sent to LLM | Chat detection (US-32) deferred, so no chat text is sent | ✅ by scope |
| NFR-34 | Lint < 300 ms | Unit test | ✅ |
| NFR-35 | Join-code entropy, hashing, attempt limits | SEC-06 to SEC-08; login SEC-11 | ✅ |
| NFR-37 | Recall by layer | §6.2, §6.4 | ✅ rule layer · AI layer measured after the snapshot |
| NFR-38 | SRS generation time and fidelity | Fidelity: `tests/api/test_srs.py`, `tests/integration/test_srs_fidelity.py` (60 of 60 verbatim in `final.md` §5); rules-only draft 1.01 s (§2.5) | ✅ fidelity · time with a model not measured |

## Appendix — Diagram Sources (Mermaid)

Each figure above is generated from the Mermaid source below. Paste a source into any Mermaid renderer (e.g. GitHub Markdown, mermaid.live, `mmdc`) to edit and re-render it.

#### Figure 1: Load test — target vs measured latency in seconds (measured bars are barely visible because they are far below target)

```mermaid
xychart-beta
  title "Measured vs target (seconds)"
  x-axis ["NFR-24 msg p95", "NFR-25 card p90", "NFR-26 report p90", "NFR-32 map p95"]
  y-axis "seconds" 0 --> 90
  bar [1, 60, 90, 2]
  bar [0.028, 1.6, 0.96, 0.034]
```
