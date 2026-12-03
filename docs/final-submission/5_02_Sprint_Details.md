> Converted from the final-submission document `5_02_Sprint_Details.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**Sprint Details**

Goal, dates, stories, points, owners and status of Sprints 0–7, with one sequence and one class diagram per sprint

| **Field** | **Value** |
|---|---|
| Document | 02 — Sprint Details |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | Sprint Plan v5, feature-catalog.md, project-status.md, evidence/pull_requests.md, backend/app and frontend/src on main @ 57d7906 (29 Nov 2026) |

## 1. Overview

The project ran for 14 weeks: Sprint 0 (1 week), Sprints 1–6 (2 weeks each) and a release week, Sprint 7. Checkpoint CP1 was at the end of Week 7 (after S3), CP2 at the end of Week 11 (after S5), and the final demo is in Week 14. The submission deadline is 3 Dec 2026.

**About dates.** The Sprint Plan gives sprints in **weeks**, not calendar dates. Each sprint below gives the planned weeks and the **actual merge window**: the first and last merge dates of that sprint's pull requests, from `evidence/pull_requests.md`. Several sprints' PRs were merged together late (for example most Sprint 3–5 PRs merged 15–21 Nov), so a merge window is not the same as the working period. **Calendar dates (from the team):** Sprint 0 ran at the **end of September 2026**, Sprints 1–3 in **October 2026** and Sprints 4–6 in the **first two weeks of November 2026**; Sprint 7, the release week, runs until the submission on 3 Dec 2026. The team gave months, not exact days, so no day-level dates are given here. Because the merge windows of Sprints 3–6 (15–29 Nov) fall after these working periods, the PRs were merged after the sprints ended; document 12 (slide 8) counts this as a mistake.

**About the diagrams.** Each sprint has one sequence diagram and one class diagram. Both are drawn from the code on `main` (`backend/app/`, `frontend/src/`), using real module, class, function and route names, not the planned design.

### 1.1 Sprint summary

| **Sprint** | **Weeks** | **Goal** | **Planned pts** | **Done on** `main` **(pts)** | **Merge window (actual)** | **Scrum Master** | **Status** |
|---|---|---|---|---|---|---|---|
| S0 | 1 | Re-baseline: tenancy and permission migration, spikes (WebSocket, map library), contracts, wireframes, benchmark plan | 0 (enablers) | — | 2026-09-23 → 2026-11-03 | Parth | ✅ Complete |
| S1 | 2–3 | Join by code, roles, workspaces and projects with compulsory context, upload and extract an SRS | 37 | 37 | 2026-10-18 → 2026-11-13 | Parth | ✅ Complete (9/9 stories) |
| S2 | 4–5 | Detection engine, real-time channels, custom roles | 38 | 38 | 2026-11-07 → 2026-11-14 | Dhvani | ✅ Complete (7/7) |
| S3 | 6–7 | Composer, live analysis, live map, review → CP1 | 37 | 37 | 2026-11-15 → 2026-11-19 | Bansil | ✅ Complete (7/7) |
| S4 | 8–9 | Issues (AI and human-raised), PR-style change requests, findings delta, agreement rules, versions | 37 | 37 | 2026-11-18 → 2026-11-19 | Pranshu | ✅ Complete (7/7) |
| S5 | 10–11 | AI suggestions with feedback, decision rules, rule-based cross-checks, notifications, dashboard, baselines, lint and pre-flight → CP2 | 38 | 38 | 2026-11-21 → 2026-11-21 | Heet | ✅ Complete (8/8) |
| S6 | 12–13 | Written change log, map preview and time slider, LLM-generated updated SRS, export + open-items report, compliance, severity, votes | 37 | 37 | 2026-11-24 → 2026-11-29 | Keval | ✅ Complete (10/10) |
| S7 | 14 | Release: bug bash, deployment freeze, demo data, rehearsal, final report | 0 | — | 2026-11-23 → 2026-12-02 | Madhav | ✅ Complete (updated 3 Dec 2026, see §9) |

Totals: 224 points were scheduled in S1–S6 and **all 224 are done on main** at `57d7906` (48 of 48 stories). The last Sprint 6 stories were merged on 29 Nov 2026 (#106–#109, #111, #116, #118, #128, #129).

The S1 and S6 sections of the Sprint Plan say "34 points" and "35 points" in their headings, but their story tables add up to 37 each, which matches the plan's calendar table (37 · 38 · 37 · 37 · 38 · 37). This document uses 37.


Figure 1: Planned vs done-on-main story points per sprint

Light bars are planned points; dark bars are points done on `main` at `57d7906`. Every sprint delivered its planned points.

### 1.2 Team and Scrum roles

| **Member** | **Role from Sprint 3 (feature ownership)** |
|---|---|
| Parth | Backend lead, integration lead; reviews every migration and permission change |
| Dhvani | Real-time, map backend, DevOps |
| Bansil | Authoring and the updated SRS |
| Pranshu | Composer, change requests, baselines, SRS API; app shell |
| Heet | Retrieval, impact, reviews, change log |
| Keval | LLM and AI quality; reviews every LLM call |
| Madhav | Clarification and consequences |
| Abhijeet | Map UI, issues, notifications and compliance backends, changes API |
| Abhyudit | Testing (accuracy) + features |
| Affan | Testing (E2E, security) + features |

The Scrum Master rotated each sprint as shown in the summary table. From Sprint 3 the work was divided **by feature, not by layer** (PR #75): each owner built a feature's backend, UI and tests. (The planning documents spell Dhvani's name "Dhavni didi"; this document uses her Git identity's spelling.)

## 2. Sprint 0

| **Field** | **Value** |
|---|---|
| Goal | Re-baseline: tenancy and permission migration, spikes (WebSocket, map library), contracts, wireframes, benchmark plan |
| Weeks | 1 |
| Calendar dates | End of September 2026 (team) |
| Actual merge window | 2026-09-23 → 2026-11-03 (first and last merged PR of the sprint) |
| Points | 0 (enablers / release) |
| Scrum Master | Parth |
| Status | ✅ Complete |

### Plan details (from the Sprint Plan v5)

| **Member** | **Tasks** |
|---|---|
| Parth | Migrations `0003` (severity, `escalated`) and `0004` (projects, memberships, **roles and permissions** with the 9 defaults seeded); `require_permission()` skeleton; existing RBAC and isolation tests passing on it |
| Dhvani | WebSocket + Redis pub/sub spike; **map library spike with Abhijeet** (Cytoscape.js vs React Flow, 500 nodes / 2,000 edges, NFR-33); `graph.delta` event schema; Compose and CI for new packages |
| Bansil | Composer field schema and draft model with Pranshu; EARS template definitions with Keval; **project brief schema** (required and optional fields); G3 plan |
| Pranshu | App shell, routing, component kit (buttons, badges with icon + text, drawer, tabs); start login and sign-up-with-code screens |
| Heet | Confirm embedding model; measure similar-requirement hint latency (target < 500 ms server time); draft `analyse_text()` contract |
| Keval | `LLMClient` adapter; prompt v1 with delimited inputs and a **context-pack slot**; **lint pattern catalogue v1** (shared with DR-07); `BudgetGuard` design |
| Madhav | Join code design (format, hashing, limits, approval); `ImpactReport` and checks schema |
| Abhijeet | Wireframes from `IT314_RCD_Interface_Design_v5.md` turned into clickable prototypes for US-22; map spike with Dhvani |
| Abhyudit | Benchmark v2 plan: planted-conflict SRS, 40 post-style requirements, 10 scripted change requests with known affected sets and owners |
| Affan | Playwright skeleton in CI; **permission test matrix** (permission × role) generated from the catalogue |

**Exit criteria:** the contracts in `IT314_RCD_Design_Update_v5.md` §6 agreed in writing; `docker compose up` works with the new schema; an event reaches sockets on two API processes; the map library is chosen; Step 7 decisions sent to stakeholders (`IT314_RCD_Scope_Extension_v5.md` §11).

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #1 | Merged | 2026-09-23 | ParthAgrawal-07 | Create workflows |
| #2 | Merged | 2026-09-25 | ParthAgrawal-07 | Merge Project Documents in main |
| #3 | Merged | 2026-09-25 | ParthAgrawal-07 | CI: add linting (ruff/eslint), type-checking (mypy/tsc), and Docker b… |
| #4 | Merged | 2026-09-27 | Bansil08 | Scaffold ingestion module (Sprint 0) |
| #6 | Merged | 2026-09-29 | ParthAgrawal-07 | Sprint 0 (Parth): DB schema, auth skeleton, Docker Compose, CI/CD, dev tooling |
| #9 | Merged | 2026-10-13 | PrimeNotFound | docs: add Sprint 0 clarification and impact design |
| #11 | Merged | 2026-10-13 | pranshu-chovatiya | Create Wireframes |
| #13 | Merged | 2026-10-14 | abhyudits | test: extend pytest structure (markers, packages, sample path fixture) |
| #14 | Merged | 2026-10-13 | pranshu-chovatiya | Docs/sprint 0 wireframes |
| #15 | Merged | 2026-10-13 | pranshu-chovatiya | Added readme code |
| #16 | Merged | 2026-10-14 | abhyudits | test: add planted-conflicts benchmark (labeling guide, SRS v1, labels) |
| #17 | Merged | 2026-10-26 | Affan689 | test(frontend): Sprint 0 - Vitest setup and per-story QA checklist te… |
| #18 | Merged | 2026-10-14 | Bansil08 | chore: tidy repo structure, add CODEOWNERS, fix sample SRS fixture |
| #20 | Merged | 2026-10-14 | abhyudits | test: isolate similarity threshold env test from container environment |
| #21 | Merged | 2026-10-26 | kevaldarji6126 | feat(classification): Sprint 0 classification prompts and Pydantic output schemas |
| #22 | Merged | 2026-10-15 | aprk05 | Add requirements conflict detector wireframes |
| #28 | Merged | 2026-10-22 | Bansil08 | docs: add RCD v5 planning documents |
| #29 | Merged | 2026-10-22 | Bansil08 | docs: sync docs/engineering with the RCD v5 planning documents |
| #32 | Merged | 2026-10-26 | the-heet-shah | feat(embeddings): Sprint 0-1 embedding stage, pgvector store, and hint latency spike |
| #33 | Merged | 2026-10-26 | ParthAgrawal-07 | docs: add ADR-30 detection strategy and ADR-31 AI providers |
| #34 | Merged | 2026-10-26 | ParthAgrawal-07 | chore(repo): add AGENTS.md, CLAUDE.md and CodeRabbit config |
| #35 | Merged | 2026-10-26 | kevaldarji6126 | feat(classification): LLM client, context pack, and classifier skelet… |
| #36 | Merged | 2026-11-03 | DC-01051 | Implement sprint0 real-time graph foundation |

### Sequence diagram


Figure 2: S0 sequence — real-time foundation: WebSocket handshake, subscribe and event fan-out (app/realtime)

### Class diagram


Figure 3: S0 class diagram — tenancy and permission model (migration 0004) and the event bus

## 3. Sprint 1

| **Field** | **Value** |
|---|---|
| Goal | Join by code, roles, workspaces and projects with compulsory context, upload and extract an SRS |
| Weeks | 2–3 |
| Calendar dates | October 2026 (team) |
| Actual merge window | 2026-10-18 → 2026-11-13 (first and last merged PR of the sprint) |
| Points | 37 planned · 37 done on `main` |
| Scrum Master | Parth |
| Status | ✅ Complete (9/9 stories) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-01 | Upload SRS Document into a Project | Must | 5 | Parth (API), Pranshu (UI) | ✅ Done (#7, #26, #37) |
| US-02 | Automatic Requirement Extraction | Must | 5 | Bansil | ✅ Done (#8) |
| US-03 | Track Long-Running Analysis Progress | Must | 3 | Dhvani (Celery), Pranshu (UI) | ✅ Done (#43) |
| US-04 | View Extracted Requirements List | Must | 3 | Parth (API), Pranshu (UI) | ✅ Done (#26, #37) |
| US-19 | Authenticate via JWT (Sign-Up Only with a Code, SSO Later) | Must | 5 | Parth (backend), Pranshu (login UI) | ✅ Done (#26, #37, #45) |
| US-24 | Create a Workspace and Projects | Must | 3 | Parth (backend), Abhijeet (UI) | ✅ Done (#26, #39) |
| US-25 | Join a Workspace with a Code or Invite Link | Must | 5 | Madhav (backend), Abhijeet (UI) | ✅ Done (#40, #39) |
| US-27 | Enforce Roles and Permissions | Must | 5 | Parth (backend), Affan (permission tests) | ✅ Done (#26, #38) |
| US-60 | Project Context Required Before Analysis | Must | 3 | Bansil (context service, SRS draft of the brief), Abhijeet (setup wizard UI), Keval (context pack in prompts) | ✅ Done (#27, #39) |

### Plan details (from the Sprint Plan v5)

**Enablers:** Heet — embedding stage; Keval — classifier skeleton and retries; Dhvani — event bus; Abhyudit — label the benchmark; Affan — E2E create code → join → upload, join-code brute-force test. **Exit criteria:** a project cannot be analysed until its PM uploads an initial SRS or confirms a brief; AI-drafted brief fields are labelled until confirmed; a PM creates a code; a developer signs up with it, gets the Developer role, uploads the planted SRS and sees its requirements with printed IDs; the permission matrix test passes.

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #7 | Merged | 2026-10-18 | ParthAgrawal-07 | Sprint 1 (Parth): document upload endpoint, validation, storage and extraction task (US-01) |
| #8 | Merged | 2026-10-22 | Bansil08 | US-02: Requirement extraction & segmentation, printed IDs and sections (Bansil, S0–S1, v5) |
| #26 | Merged | 2026-10-20 | ParthAgrawal-07 | US-19/24/27/01/04: tenancy, permission-based roles, sign-up with code, projects (Sprint 0–1) |
| #27 | Merged | 2026-10-22 | Bansil08 | US-60 + Sprint 0 contracts: project context, AI-drafted brief, EARS templates, composer schema (Bansil, S0–S1) |
| #30 | Merged | 2026-10-30 | abhyudits | E-S0/S1: benchmark v2 plan, srs_v1 review, planted SRS, labels, and upload/extraction tests |
| #37 | Merged | 2026-11-03 | pranshu-chovatiya | feat(frontend): app shell, component kit, auth, upload, requirements list |
| #38 | Merged | 2026-11-02 | Affan689 | test(permissions): US-27 permission matrix and join-code security tests |
| #39 | Merged | 2026-11-04 | aprk05 | Feature/sprint 1 UI foundation |
| #40 | Merged | 2026-11-02 | PrimeNotFound | feat(auth): implement join codes lifecycle and consequences schemas (… |
| #41 | Merged | 2026-11-02 | ParthAgrawal-07 | feat(auth): list a workspace's assignable roles |
| #43 | Merged | 2026-11-03 | DC-01051 | feat(processing): US-03 analysis progress and realtime updates |
| #44 | Merged | 2026-11-03 | ParthAgrawal-07 | refactor(auth): remove the TEST1234 development join-code stub |
| #45 | Merged | 2026-11-04 | ParthAgrawal-07 | feat(auth): silent re-login with a rotating refresh cookie (US-19) |
| #48 | Merged | 2026-11-07 | Bansil08 | docs: G3 plan for filtering headings and prose from extraction (Bansil, S0) |
| #55 | Merged | 2026-11-13 | Affan689 | test(e2e): Playwright smoke and Sprint 1 create-code, join, upload flow |

### Sequence diagram


Figure 4: S1 sequence — join with a code, then upload an SRS and extract requirements

### Class diagram


Figure 5: S1 class diagram — projects with context, join codes, documents and ingestion

## 4. Sprint 2

| **Field** | **Value** |
|---|---|
| Goal | Detection engine, real-time channels, custom roles |
| Weeks | 4–5 |
| Calendar dates | October 2026 (team) |
| Actual merge window | 2026-11-07 → 2026-11-14 (first and last merged PR of the sprint) |
| Points | 38 planned · 38 done on `main` |
| Scrum Master | Dhvani |
| Status | ✅ Complete (7/7) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-05 | Detect Requirement Issues (5-Category Classification) | Must | 13 | Keval (classification), Heet (embeddings, candidates), Abhyudit (accuracy) | ✅ Done (#42, #46, #52, #58) |
| US-07 | Explain Findings with Confidence Score & Context | Must | 5 | Keval, Abhijeet (findings UI) | ✅ Done (#42, #59) |
| US-22 | Validate Flagged Output and Workspace Flows with Low-Fidelity Previews | Could | 3 | Abhyudit, Affan (sessions), Abhijeet (prototypes) | ✅ Done (#56) |
| US-26 | Remove Members, Change Roles, Leave a Workspace | Must | 3 | Parth (backend), Abhijeet (UI) | ✅ Done (#47, #59) |
| US-28 | Create and Manage Channels | Must | 3 | Madhav (backend), Pranshu (UI) | ✅ Done (#50, #57) |
| US-29 | Real-Time Messaging with Threads and Mentions | Must | 8 | Dhvani (WebSocket, event bus), Pranshu (chat UI) | ✅ Done (#51, #57) |
| US-49 | Custom Roles and Permission Sets | Should | 3 | Parth (backend), Abhijeet (UI) | ✅ Done (#47, #59) |

### Plan details (from the Sprint Plan v5)

**US-05 milestones:** 5a conflicts by day 4 · 5b duplicates and ambiguous by day 7 · 5c incomplete and dependent by day 9. **Enablers:** Parth — per-pair classification status (G1), orchestration; Bansil — post backend and drafts, G3 cleanup; Dhvani — graph API v0 (`GET /graph`) from stored findings; Madhav — clarification prompt drafts. **Midpoint rule:** if 5a is not done by day 5, move US-07, US-49 and US-22 to Sprint 3. **Exit criteria:** findings with confidence on the planted SRS; first precision/recall numbers; two browsers chat in real time; a custom role "Client reviewer" can review but not propose.

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #42 | Merged | 2026-11-13 | kevaldarji6126 | feat(classification): US-05 classification, US-07 findings API (Sprint 2) |
| #46 | Merged | 2026-11-13 | the-heet-shah | feat(embeddings): US-05 candidate pair generation and cosine pre-filter |
| #47 | Merged | 2026-11-07 | ParthAgrawal-07 | feat(auth): members, custom roles and project roles (US-26, US-49) |
| #49 | Merged | 2026-11-08 | Bansil08 | feat(intake): drafts, requirement posts and G3 cleanup (Bansil, S2) |
| #50 | Merged | 2026-11-07 | PrimeNotFound | feat(channels): implement project channels lifecycle and unread counts (US-28) |
| #51 | Merged | 2026-11-07 | DC-01051 | feat: add channel messages and project graph API |
| #52 | Merged | 2026-11-13 | ParthAgrawal-07 | feat(analysis): orchestrate embed, candidates and classification (US-05) |
| #53 | Merged | 2026-11-13 | pranshu-chovatiya | Sprint 2 – Channels UI implementation (us‑28‑us‑29) & temporary repo snapshot |
| #56 | Merged | 2026-11-13 | abhyudits | feat(eval): benchmark runner and first accuracy report (US-05, US-22) |
| #57 | Merged | 2026-11-13 | pranshu-chovatiya | feat(frontend): implement Sprint 2 channels and messaging (US-28, US-29) |
| #58 | Merged | 2026-11-13 | the-heet-shah | feat(embeddings): US-05 candidate pair generation and cosine pre-filter |
| #59 | Merged | 2026-11-14 | ParthAgrawal-07 | feat(frontend): findings, members and roles UI (US-07, US-26, US-49) |

### Sequence diagram


Figure 6: S2 sequence — document analysis run: embed, candidates, classify (US-05, US-07)

### Class diagram


Figure 7: S2 class diagram — detection engine (embeddings, candidates, classification, LLM transports)

`AnthropicTransport` is still in `llm_client.py` on `main`, although ADR-31 keeps only Gemini and Groq; it cannot be reached, because `Settings.llm_provider` accepts only `gemini` or `groq`. Sprint 2 also delivered channels and messaging (US-28, US-29) and custom roles (US-49); their classes are `Channel`, `ChannelMember`, `ChannelRead`, `Message` (`app/models/channel.py`) and the custom-role use of `Role`/`RolePermission` (S0 diagram).

## 5. Sprint 3

| **Field** | **Value** |
|---|---|
| Goal | Composer, live analysis, live map, review → CP1 |
| Weeks | 6–7 |
| Calendar dates | October 2026 (team) |
| Actual merge window | 2026-11-15 → 2026-11-19 (first and last merged PR of the sprint) |
| Points | 37 planned · 37 done on `main` |
| Scrum Master | Bansil |
| Status | ✅ Complete (7/7) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-09 | Generate Clarification Questions | Must | 5 | Madhav | ✅ Done (#60) |
| US-10 | Suggest Resolutions & Human Review of Findings | Must | 5 | Affan (review state, protected guard, review UI), Parth (review and lifecycle tables) | ✅ Done (#63, #69) |
| US-14 | Live Requirements Map | Must | 8 | Dhvani (graph revisions, deltas, narrator, positions), Abhijeet (map UI, changes feed, applying live deltas on the map) | ✅ Done (#36, #61, #63, #71) |
| US-30 | Requirement Composer with EARS Templates | Must | 5 | Pranshu (backend and composer UI) | ✅ Done (#68) |
| US-31 | Live Analysis of a Posted Requirement | Must | 8 | Heet (incremental retrieval, similar hints), Keval (classification, budget, result card), Abhyudit (requirement runs) | ✅ Done (#62, #64, #65, #70) |
| US-36 | Owners, Stakeholder Groups and Ownership Requests | Should | 3 | Bansil (backend and UI) | ✅ Done (#67) |
| US-37 | Requirement Lifecycle States | Must | 3 | Parth | ✅ Done (#66) |

### Plan details (from the Sprint Plan v5)

**Integration Checkpoint 1 (end of Week 7) — must demonstrate:**

- Document path: upload → extraction → findings with confidence → clarification → review action, and the **map built from the result**.
- Collaboration path: join with a code → write a requirement in the composer → result card in the thread within 60 s → **every open map shows the new node and its conflict edge within 2 s of the analysis, and the feed under the map says so in writing** → owner @mentioned.
- Accuracy report (precision/recall/F1 per category; document-style and post-style separately; **with and without the context pack**, NFR-39).
- Tenant isolation over REST and WebSocket; a viewer cannot see the composer.

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #60 | Merged | 2026-11-18 | PrimeNotFound | feat(clarifications): questions, thread posts and answers (US-09) |
| #61 | Merged | 2026-11-15 | DC-01051 | feat(graph): add live graph revisions and deltas |
| #62 | Merged | 2026-11-15 | the-heet-shah | feat(embeddings): incremental retrieval and similar-requirement hints (US-31, FR-83) |
| #63 | Merged | 2026-11-18 | aprk05 | feat(frontend): map, review actions and graph deltas UI (US-14, US-10) |
| #64 | Merged | 2026-11-15 | the-heet-shah | Us 31 retrieval hints |
| #65 | Merged | 2026-11-18 | kevaldarji6126 | feat(classification): live classification, Redis budget guard, model provenance, result card (US-31) |
| #66 | Merged | 2026-11-18 | ParthAgrawal-07 | feat(lifecycle): requirement lifecycle states and sign-off (US-37) |
| #67 | Merged | 2026-11-18 | Bansil08 | feat(ownership): owners, stakeholder groups and ownership requests (US-36) |
| #68 | Merged | 2026-11-18 | pranshu-chovatiya | feat: requirement composer with EARS templates — backend and UI (US-30) |
| #69 | Merged | 2026-11-18 | Affan689 | feat(review): US-10 human review of findings with the protected guard |
| #70 | Merged | 2026-11-18 | ParthAgrawal-07 | feat(analysis): requirement runs for posted requirements (US-31) |
| #93 | Merged | 2026-11-19 | abhyudits | E-S3: CP1 post-style benchmark, runner options and accuracy report |

### Sequence diagram


Figure 8: S3 sequence — post a requirement, live analysis, result card and live-map delta (US-30, US-31, US-14) (turned 90° to fit the page)

### Class diagram


Figure 9: S3 class diagram — composer, lifecycle, ownership, review and live map

## 6. Sprint 4

| **Field** | **Value** |
|---|---|
| Goal | Issues (AI and human-raised), PR-style change requests, findings delta, agreement rules, versions |
| Weeks | 8–9 |
| Calendar dates | First two weeks of November 2026 (team) |
| Actual merge window | 2026-11-18 → 2026-11-19 (first and last merged PR of the sprint) |
| Points | 37 planned · 37 done on `main` |
| Scrum Master | Pranshu |
| Status | ✅ Complete (7/7) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-11 | Change-Impact Analysis Engine | Must | 8 | Heet (impact analysis, relationship queries) | ✅ Done (#80, #82) |
| US-12 | Maintain Requirement Version History | Must | 3 | Affan (backend and UI) | ✅ Done (#74) |
| US-33 | Open a Change Request (Change Editor) | Must | 5 | Bansil (intake, change editor, diff view), Heet (change-request API client), Pranshu (change-request list and page) | ✅ Done (#76, #79, #80) |
| US-34 | Consequence Checks for a Change Request | Must | 8 | Madhav (checks, findings delta, risk, Checks tab), Keval (narrative) | ✅ Done (#73, #77) |
| US-35 | Review and Merge | Must | 5 | Heet (reviews, review requests, Reviews tab), Parth (merge, needs-update, agreement guard), Affan (merge box) | ✅ Done (#72, #74, #81, #83, #88) |
| US-52 | Requirement Issues and Auto Conflict Issues | Must | 5 | Dhvani (auto conflict issues, issues client), Abhijeet (issue API, list, page, comments) | ✅ Done (#71, #78, #86) |
| US-56 | Raise a Concern (Human-Raised Findings) | Must | 3 | Abhyudit (backend and UI) | ✅ Done (#84) |

### Plan details (from the Sprint Plan v5)

**Order inside the sprint:** week 1 — US-11, US-33, US-52, US-56; week 2 — US-34, US-35 on top of them. Pranshu starts the change-request page against a fixed sample JSON on day 1. **Testing:** Abhyudit checks each scripted change request's affected set and findings delta (resolved, new, still open) and that auto issues are assigned to the right owners; Affan tests no self-approval, compliance sign-off, merge permission, "needs update", and that editing a proposal dismisses earlier approvals (FR-98). **Exit criteria:** a two-owner conflict opens an issue; a change request with Resolves ISS-n shows diff and checks, auto-requests the right reviewers, merges into the baseline as version 2, closes the issue and updates the map; a second open request on the same requirement shows "needs update".

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #71 | Merged | 2026-11-19 | aprk05 | feat(frontend): issue pages, map UI and review actions (US-52, US-14,… |
| #72 | Merged | 2026-11-19 | ParthAgrawal-07 | feat(change-requests): merge, needs-update and agreement guard (US-35) |
| #73 | Merged | 2026-11-19 | kevaldarji6126 | feat(US-34): AI narrative of consequence report and result-card source badges |
| #74 | Merged | 2026-11-19 | Affan689 | feat(history): US-12 version history and US-35 merge box |
| #75 | Merged | 2026-11-19 | ParthAgrawal-07 | docs: rebalance Sprint 3-6 ownership by feature |
| #76 | Merged | 2026-11-19 | Bansil08 | feat(change-requests): change-request intake, editor and diff view (US-33) |
| #77 | Merged | 2026-11-19 | PrimeNotFound | feat(consequences): consequence checks, delta, risk and Checks tab (US-34) |
| #78 | Merged | 2026-11-18 | DC-01051 | feat: add automatic conflict issues (US-52) |
| #79 | Merged | 2026-11-19 | pranshu-chovatiya | feat(change-requests): change-request list and page (US-33) |
| #80 | Merged | 2026-11-18 | the-heet-shah | feat(search): impact analysis, relationship queries and change-request API client (US-11, US-33) |
| #81 | Merged | 2026-11-19 | the-heet-shah | feat(reviews): review policy, reviews migration 0007c and ReviewsTab UI (US-35) |
| #82 | Merged | 2026-11-18 | the-heet-shah | Us 11 impact relations |
| #83 | Merged | 2026-11-19 | the-heet-shah | Us 35 reviews |
| #84 | Merged | 2026-11-19 | abhyudits | US-56: raise a concern (human-raised findings) with an AI-miss flag |
| #85 | Merged | 2026-11-19 | abhyudits | E-S4: scripted change requests, affected sets, findings delta and auto-issue owners |
| #86 | Merged | 2026-11-19 | Bansil08 | feat(issues): issues API client for the frontend (US-52, US-56) |
| #88 | Merged | 2026-11-19 | Bansil08 | feat(change-requests): review and merge routes for US-35 |

### Sequence diagram


Figure 10: S4 sequence — change request: open, consequence checks, reviews and merge (US-33, US-34, US-35) (turned 90° to fit the page)

### Class diagram


Figure 11: S4 class diagram — issues, change requests, reviews and consequence reports

## 7. Sprint 5

| **Field** | **Value** |
|---|---|
| Goal | AI suggestions with feedback, decision rules, rule-based cross-checks, notifications, dashboard, baselines, lint and pre-flight → CP2 |
| Weeks | 10–11 |
| Calendar dates | First two weeks of November 2026 (team) |
| Actual merge window | 2026-11-21 → 2026-11-21 (first and last merged PR of the sprint) |
| Points | 38 planned · 38 done on `main` |
| Scrum Master | Heet |
| Status | ✅ Complete (8/8) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-06 | Tune Detection Thresholds per Project | Should | 5 | Heet (threshold preview, re-analysis), Keval, Affan (settings page) | ✅ Done (#101, #103) |
| US-13 | View Requirements Quality Dashboard | Must | 5 | Abhyudit (aggregation and dashboard) | ✅ Done (#90) |
| US-38 | Inbox and Notifications | Must | 5 | Abhijeet (notifications backend), Dhvani (bell and inbox UI) | ✅ Done (#87, #100) |
| US-40 | Baseline Snapshots and Comparison | Should | 5 | Pranshu (backend and UI) | ✅ Done (#89) |
| US-45 | AI Resolution Suggestions with Human Feedback | Must | 5 | Madhav (suggestion service and feedback), Keval (prompts), Abhyudit (suggestion panel), Bansil (change request from a suggestion) | ✅ Done (#90, #95, #96, #97) |
| US-51 | Live Lint, Similar Hints, Pre-Flight Check and AI Wording | Should | 5 | Keval (lint engine, pre-flight, AI wording), Pranshu (authoring-aids API, lint tests), Bansil (authoring panel, composer wiring) | ✅ Done (#89, #96, #97) |
| US-57 | Decision Rules and Decision Owners per Project | Must | 3 | Parth (rules engine), Affan (decision owners, rules tab, project settings) | ✅ Done (#91, #98) |
| US-58 | Rule-Based Cross-Checks for Conflicts the Similarity Filter Misses | Must | 5 | Heet (attribute index, rule checks), Keval (attribute extraction), Abhyudit (recall measurement) | ✅ Done (#97, #101, #103, #110) |

### Plan details (from the Sprint Plan v5)

**Load test (Affan, Dhvani):** NFR-24 (messages), NFR-25 (live analysis), NFR-26 (checks), **NFR-32 (map freshness)**, **NFR-33 (map with 500 nodes)**.

**Integration Checkpoint 2 (end of Week 11) — must demonstrate:**

- The full loop: composer with lint and pre-flight → post → live map → auto conflict issue → **AI suggests three solutions; both owners mark their preferred one; one is edited and accepted** → pre-filled change request with checks and map preview → reviews → merge → notifications to affected owners → snapshot "v1.1" compared with "v1.0".
- Suggestion outcomes recorded in the six structured categories; an analyst rates 30 suggestions for correctness, reported next to the acceptance rate (NFR-36).
- **Recall report** on the benchmark including differently worded conflicts below the similarity threshold: caught by AI, by rule checks, missed (NFR-37). A raised concern on a conflict both missed is handled end to end.
- Dashboard counts equal database counts.
- Load-test results.
- Decision rules shown on every issue and change request; risk thresholds reviewed with Project Manager stakeholders (D11).

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #87 | Merged | 2026-11-21 | DC-01051 | feat(notifications): add inbox UI and CP2 load tests |
| #89 | Merged | 2026-11-21 | pranshu-chovatiya | feat(baselines): baseline snapshots, comparison and authoring-aids API (US-40, US-51) |
| #90 | Merged | 2026-11-21 | abhyudits | US-13, US-45: quality dashboard and AI suggestion panel |
| #91 | Merged | 2026-11-21 | ParthAgrawal-07 | feat(decision-rules): decision rules engine and API (US-57) |
| #92 | Merged | 2026-11-21 | abhyudits | E-S5: CP2 below-threshold set, recall by layer, suggestion rating study and report |
| #95 | Merged | 2026-11-21 | PrimeNotFound | feat(suggestions): AI suggestion service with append-only feedback (US-45) |
| #96 | Merged | 2026-11-21 | Bansil08 | feat(authoring): authoring panel and changes from accepted suggestions (US-51, US-45) |
| #97 | Merged | 2026-11-21 | kevaldarji6126 | feat(US-51, US-58, US-45): lint engine v2, pre-flight, AI wording, at… |
| #98 | Merged | 2026-11-21 | Affan689 | feat(decisions): US-57 decision owners, rules tab and project settings |
| #99 | Merged | 2026-11-21 | Affan689 | test(e2e): CP2 full loop from rule conflict to snapshot comparison |
| #100 | Merged | 2026-11-21 | aprk05 | feat(notifications): notifications backend and graph optimizations (U… |
| #101 | Merged | 2026-11-21 | the-heet-shah | feat(search, db): attribute index, rule cross-checks, threshold preview and re-analysis (US-58, US-06) |
| #102 | Merged | 2026-11-21 | the-heet-shah | Us 58 us 06 rule checks |
| #103 | Merged | 2026-11-21 | ParthAgrawal-07 | Sprint 5 step 2: rule checks and threshold tuning (US-58, US-06) |

### Sequence diagram


Figure 12: S5 sequence — AI suggestions with feedback, pre-filled change request, notifications (US-45, US-38) (turned 90° to fit the page)

### Class diagram


Figure 13: S5 class diagram — suggestions, notifications, decision rules, rule checks, baselines, lint

## 8. Sprint 6

| **Field** | **Value** |
|---|---|
| Goal | Written change log, map preview and time slider, LLM-generated updated SRS, export + open-items report, compliance, severity, votes |
| Weeks | 12–13 |
| Calendar dates | First two weeks of November 2026 (team) |
| Actual merge window | 2026-11-24 → 2026-11-29 (first and last merged PR of the sprint) |
| Points | 37 planned · 37 done on `main` |
| Scrum Master | Keval |
| Status | ✅ Complete (10/10) |

### Stories, points, owners and status

| **Story** | **Title** | **Priority** | **Pts** | **Owners** | **Status on** `main` |
|---|---|---|---|---|---|
| US-08 | Assign Severity to Flagged Issues | Should | 3 | Abhyudit (backend and UI) | ✅ Done (#106) |
| US-15 | Dismiss / Resolve a Flag (Feedback Loop) | Should | 3 | Keval (feedback loop and view), Pranshu (AI feedback API) | ✅ Done (#107, #128) |
| US-18 | Protect Compliance-Critical Requirements | Should — conditional | 5 | Abhijeet (backend), Dhvani (compliance UI) | ✅ Done (#116, #118) |
| US-41 | Export the Updated SRS (DOCX, PDF, Markdown) | Should | 5 | Bansil (DOCX, PDF, Markdown exporters), Pranshu (export API) | ✅ Done (#107, #108) |
| US-42 | Requirement Activity Timeline | Should | 3 | Abhyudit (backend and UI) | ✅ Done (#106) |
| US-50 | Map Preview Layer and Time Slider | Should | 5 | Dhvani (preview layer, revisions, history), Heet (time slider) | ✅ Done (#114, #111) |
| US-53 | Discussion, Votes, Watch and Links | Should | 3 | Affan (backend and UI) | ✅ Done (#122) |
| US-55 | Written Change Log and Summaries for the Map | Should | 3 | Heet (change-log backend, Changes panel), Abhijeet (changes API, change-summary route, change kinds), Keval (summary paragraph) | ✅ Done (#110, #113, #116, #111, #128) |
| US-59 | Open-Items Report Beside the Approved Baseline | Should | 2 | Abhyudit | ✅ Done (#106) |
| US-61 | Generate the Updated SRS with the LLM and Review It | Must | 5 | Bansil (generator, readiness, fidelity check, publishing), Pranshu (SRS API), Keval (section prompts, section review, SRS screen) | ✅ Done (#107, #108, #128, #129) |

### Plan details (from the Sprint Plan v5)

There is no stretch item. **Feature freeze at the end of Week 13.** Anything unfinished returns to the backlog, not into Sprint 7. **Testing:** Abhyudit — full regression, final accuracy, **SRS fidelity tests** (every baseline requirement exactly once and verbatim, no Proposed text); Affan (isolation, join codes) with Madhav (rate limits, injection in posts) — security, accessibility of core flows, production smoke tests.

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #105 | Merged | 2026-11-29 | abhyudits | E-S6: final accuracy report and SRS fidelity tests |
| #106 | Merged | 2026-11-29 | abhyudits | US-42, US-08, US-59: requirement timeline, finding severity and open-items report |
| #107 | Merged | 2026-11-29 | pranshu-chovatiya | feat(srs, exports, ai-feedback): SRS API, export API and AI feedback API (US-61, US-41, US-15) |
| #108 | Merged | 2026-11-29 | Bansil08 | feat(srs, export): updated SRS generation, readiness, fidelity and exporters (US-61, US-41) |
| #109 | Merged | 2026-11-29 | PrimeNotFound | test(security): injection in posts and rate limits (S6 testing) |
| #110 | Merged | 2026-11-24 | the-heet-shah | feat(graph): written change log, migration 0009 and rule recall tuning (US-55, US-58) |
| #111 | Merged | 2026-11-29 | the-heet-shah | Us 55 us 50 changes UI |
| #112 | Closed | — | the-heet-shah | Backned/sprint6/heet changes UI |
| #113 | Merged | 2026-11-24 | the-heet-shah | Us 55 change log |
| #114 | Merged | 2026-11-24 | DC-01051 | feat: integrate sprint 6 graph history and preview |
| #116 | Merged | 2026-11-29 | aprk05 | feat(compliance): compliance backend, protection, and changes API (US… |
| #118 | Merged | 2026-11-29 | DC-01051 | feat(compliance): add US-18 compliance UI |
| #122 | Merged | 2026-11-24 | Affan689 | feat(discussion): US-53 comments, votes, watch and human links |
| #123 | Closed | — | Bansil08 | feat(ai-feedback): feedback loop, change summary, SRS section prompts (US-15, US-55, US-61) |
| #128 | Merged | 2026-11-29 | kevaldarji6126 | feat(ai-feedback): feedback loop, change summary, SRS section prompts (US-15, US-55, US-61) |
| #129 | Merged | 2026-11-29 | kevaldarji6126 | feat(srs): updated SRS screen, readiness card, section review, SRS page and tests (US-61) |

### Sequence diagram


Figure 14: S6 sequence (a) — generate, review, check and publish the updated SRS, then export it (US-61, US-41, US-59) (turned 90° to fit the page)


Figure 15: S6 sequence (b) — link two requirements, written change log and map delta (US-53, US-55, US-50) (turned 90° to fit the page)

Sprint 6 delivered ten stories. Diagram (a) covers the Must story US-61 with US-41 and US-59; diagram (b) covers US-53, US-55 and US-50. Severity (US-08, `classification/severity.py`, `PATCH /findings/{id}/severity`), compliance (US-18, `services/compliance.py`, `api/compliance.py`), the timeline (US-42, `services/timeline.py`) and the AI feedback report (US-15, `classification/feedback_loop.py`, `api/ai_feedback.py`) appear in the class diagram.

### Class diagram


Figure 16: S6 class diagram — updated SRS, exports, severity, compliance, timeline, feedback, discussion and change log (turned 90° to fit the page)

## 9. Sprint 7

| **Field** | **Value** |
|---|---|
| Goal | Release: bug bash, deployment freeze, demo data, rehearsal, final report |
| Weeks | 14 |
| Calendar dates | Release week, after Sprint 6 until the submission on 3 Dec 2026 |
| Actual merge window | 2026-11-23 → 2026-11-29 (first and last merged PR of the sprint) |
| Points | 0 (enablers / release) |
| Scrum Master | Madhav |
| Status | 🟡 In progress |

> **Update, 3 Dec 2026 (not in the submitted `.docx`).** Sprint 7 is complete. Its merge window ran to
> **2 Dec 2026**: 25 more PRs merged to `main` (#131–#157), the last being #157 (`782fad8`). They are post-review
> fixes, AI-quality work (ADR-34 to ADR-36), open sign-up (ADR-37), coverage and the CohereSpace rebrand; no new
> stories. Every merge deployed after backend CI, frontend CI and E2E passed. The full list with authors is in
> [`history.md`](../engineering/history.md#sprint-7--release-and-final-push-30-nov--2-dec-2026), and the tests on
> `782fad8` are in [`docs/testing/README.md`](../testing/README.md). Still open: #104, #115, #117, #159, #160.

### Plan details (from the Sprint Plan v5)

| **Day** | **Activity** | **Lead** |
|---|---|---|
| 1 | Bug bash on the deployed system, all members | Affan |
| 2–3 | Blocking fixes only; deployment freeze end of day 3 | Parth, Dhvani |
| 3 | Demo data: 1 workspace, 3 projects (each with its context), 10 members in different roles, planted scenarios, one published SRS v1.0 | Abhyudit, Bansil |
| 4 | Demo script and two rehearsals | Pranshu, Abhijeet |
| 4–5 | Final report: accuracy, load, usability, retrospective, extensions (`IT314_RCD_Scope_Extension_v5.md` §12) | Madhav, Heet, Keval |
| 5 | **Final demo** | All |

### Pull requests

| **PR** | **State** | **Merged** | **Author** | **Title** |
|---|---|---|---|---|
| #94 | Closed | — | the-heet-shah | fix(docker): mount backend volume in migrate and beat, fix worker healthchecks and enforce LF |
| #104 | Open | — | ParthAgrawal-07 | Verify #94 Docker runtime fixes against current main |
| #115 | Open | — | kevaldarji6126 | docs: Comprehensive Code Review — Security, Architecture & Quality Audit |
| #117 | Open | — | kevaldarji6126 | chore: add SECURITY.md, CONTRIBUTING.md, fix config/LLM provider type, add pipeline timing logs |
| #119 | Merged | 2026-11-23 | ParthAgrawal-07 | feat(infra): single-VM production stack and deploy on push to main |
| #120 | Merged | 2026-11-23 | ParthAgrawal-07 | fix(frontend): send a first-run admin to create a workspace |
| #121 | Merged | 2026-11-23 | ParthAgrawal-07 | docs: add bug and feature issue forms |
| #124 | Merged | 2026-11-28 | Bansil08 | fix(ingestion): rebuild borderless PDF tables from line positions (US-02, FR-03) |
| #125 | Merged | 2026-11-28 | ParthAgrawal-07 | fix(auth): rate-limit login attempts per e-mail and per address |
| #126 | Merged | 2026-11-28 | ParthAgrawal-07 | docs: sync status, design and test docs with main for submission |
| #127 | Merged | 2026-11-29 | Affan689 | test: add realtime, merge-rule and CP1 e2e tests, map freshness load test |
| #130 | Merged | 2026-11-29 | Affan689 | test: add isolation, accessibility and production smoke tests |

### Sequence diagram


Figure 17: S7 sequence — release: deploy on every push to main (deploy-azure.yml, PR #119) (turned 90° to fit the page)

### Class diagram


Figure 18: S7 class diagram — runtime configuration and health checks the release relies on (turned 90° to fit the page)

Sprint 7 added no new domain classes. Its merged work on `main` is the production stack and deploy-on-push (#119), a first-run fix that sends a new admin to create a workspace (#120), issue templates (#121), borderless PDF tables (#124), the login rate limit (#125, `login_attempts_per_minute` = 10 per e-mail, `login_ip_attempts_per_minute` = 30 per address), a documentation sync (#126) and catch-up tests: real-time, merge rules and CP1 end-to-end (#127), tenant isolation, accessibility and production smoke tests (#130). The diagram shows the existing configuration and health classes that the deployment depends on.

## 10. Deviations from the plan

| **Sprint** | **Planned** | **What happened (from code and PR evidence)** |
|---|---|---|
| S1 | Sprint heading says 34 points | The stories add up to 37, as in the calendar. All 9 merged |
| S2 | US-05 split 5a/5b/5c with a midpoint rule | All 7 stories merged 7–14 Nov; the midpoint rule was not needed |
| S3–S5 | Two-week sprints | Most S3–S5 PRs were merged together between 15 and 21 Nov (see merge windows) |
| S6 | 10 stories, 37 points, feature freeze end of Week 13 | All 10 merged; seven of them (US-08, US-15, US-18, US-41, US-42, US-59, US-61) and the rest of US-50 and US-55 were merged on 29 Nov, in the release week. PR #123 was closed unmerged and its work re-opened as #128 |
| S7 | Release week | Deployment to an Azure VM (#119) merged 23 Nov; the Sprint 6 PRs, the login rate limit (#125) and catch-up tests (#127, #130) merged 28–29 Nov; CI, E2E and deploy green on `57d7906`. Bug bash, demo data and rehearsal in progress |

## Appendix — Diagram Sources (Mermaid)

Each figure above is generated from the Mermaid source below. Paste a source into any Mermaid renderer (e.g. GitHub Markdown, mermaid.live, `mmdc`) to edit and re-render it.

#### Figure 1: Planned vs done-on-main story points per sprint

```mermaid
xychart-beta
  title "Story points per sprint"
  x-axis [S1, S2, S3, S4, S5, S6]
  y-axis "Points" 0 --> 40
  bar [37, 38, 37, 37, 38, 37]
  bar [37, 38, 37, 37, 38, 37]
```

#### Figure 2: S0 sequence — real-time foundation: WebSocket handshake, subscribe and event fan-out (app/realtime)

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (app/socket.ts)
  participant G as WS gateway<br/>realtime/gateway.py
  participant AC as access / auth<br/>(membership check)
  participant F as RedisFanout
  participant R as Redis pub/sub
  participant P as API or worker<br/>realtime/bus.py
  B->>G: connect /ws
  G-->>B: accept
  B->>G: {type: auth, token}
  G->>G: _authenticate(): verify JWT within AUTH_TIMEOUT_SECONDS
  alt invalid or late
    G-->>B: close(CLOSE_UNAUTHENTICATED)
  else valid
    G-->>B: {type: ready, user_id}
  end
  B->>G: {type: subscribe, project_id}
  G->>AC: _check_subscription(user, frame)
  alt not a member
    AC-->>G: AppError
    G-->>B: {type: error, code: not_found}
  else member
    G->>F: add(workspace_id)
    F->>R: SUBSCRIBE channel_for(workspace_id)
    G-->>B: {type: subscribed, workspace_id, project_id}
  end
  P->>R: RedisEventBus.publish(Event)
  R-->>F: message
  F-->>G: decode(raw) → Event
  G-->>B: _forward(): event for a subscribed project/channel
  B->>G: {type: ping}
  G-->>B: {type: pong}
```

#### Figure 3: S0 class diagram — tenancy and permission model (migration 0004) and the event bus

```mermaid
classDiagram
  direction LR
  class User {
    +UUID id
    +str email
    +str full_name
    +str hashed_password
    +PlatformRole platform_role
    +bool is_active
  }
  class Workspace {
    +UUID id
    +str name
    +float similarity_threshold
  }
  class Membership {
    +UUID user_id
    +UUID workspace_id
    +UUID role_id
    +str stakeholder_group
    +datetime joined_at
    +datetime ended_at
  }
  class Role {
    +UUID workspace_id
    +str name
    +bool is_default
    +datetime deleted_at
  }
  class RolePermission {
    +UUID role_id
    +str permission
    +bool protected_only
  }
  class DefaultRole {
    <<enumeration>>
    OWNER ADMIN PROJECT_MANAGER
    BUSINESS_ANALYST DEVELOPER QA_ENGINEER
    STAKEHOLDER COMPLIANCE_REVIEWER VIEWER
  }
  class EventBus {
    <<interface>>
    +publish(event)
  }
  class RedisEventBus {
    +publish(event)
  }
  class InProcessEventBus {
    +publish(event)
    +subscribe(workspace_id, listener)
    +clear()
  }
  class Event {
    +str type
    +UUID workspace_id
    +UUID project_id
    +dict payload
  }
  class Fanout {
    <<interface>>
    +add(workspace_id)
  }
  class RedisFanout
  class MemoryFanout
  User "1" --> "*" Membership
  Workspace "1" --> "*" Membership
  Membership "*" --> "1" Role
  Role "1" *-- "*" RolePermission
  Role ..> DefaultRole : seeded from
  EventBus <|.. RedisEventBus
  EventBus <|.. InProcessEventBus
  EventBus ..> Event : publishes
  Fanout <|.. RedisFanout
  Fanout <|.. MemoryFanout
```

#### Figure 4: S1 sequence — join with a code, then upload an SRS and extract requirements

```mermaid
sequenceDiagram
  autonumber
  actor PM as Project Manager
  actor Dev as New member
  participant API as FastAPI (api/auth.py, api/join_codes.py, api/documents.py)
  participant JC as services/join_codes.py
  participant SU as services/signup.py
  participant ST as LocalFileStorage
  participant DB as PostgreSQL
  participant Q as Redis (Celery broker)
  participant W as Worker: documents.process
  PM->>API: POST /workspaces/{w}/join-codes {role, expiry, max_uses}
  API->>JC: create_code() → generate_code(), hash_code()
  JC->>DB: INSERT join_codes (code_hash only)
  API-->>PM: 201 code shown once
  Dev->>API: POST /auth/signup {email, password, code}
  API->>API: enforce(limiter) per IP and per e-mail
  API->>SU: register_with_code()
  SU->>JC: redeem(code, user) → Membership
  API-->>Dev: 200 access token + refresh cookie
  Dev->>API: POST /projects/{p}/documents (multipart, import_mode)
  API->>API: require_permission(doc.upload / baseline.manage)
  API->>ST: stage stream, sha256, size limit
  API->>API: upload_validation: extension + magic bytes + structure
  API->>DB: INSERT document (status queued)
  API->>ST: commit(staged, key) (atomic move)
  API->>Q: dispatch_processing(document_id)
  API-->>Dev: 202 Accepted {document_id}
  Q->>W: process_document_task(document_id)
  W->>DB: claim row FOR UPDATE, status processing
  W->>W: DOCXParser / PDFParser.parse() → Segmenter.run() (printed IDs kept)
  W->>DB: requirements + RequirementVersion v1, status done
  W->>Q: analysis_progress events → WebSocket
  Dev->>API: GET /projects/{p}/requirements
  API-->>Dev: Page[RequirementRead]
```

#### Figure 5: S1 class diagram — projects with context, join codes, documents and ingestion

```mermaid
classDiagram
  direction LR
  class Project {
    +UUID workspace_id
    +str name
    +ProjectStatus status
    +int context_version
    +float similarity_threshold
    +float confidence_threshold
    +int llm_budget_monthly_calls
  }
  class ProjectContext {
    +int version
    +str purpose
    +str scope_in
    +str scope_out
    +list actors
    +list glossary
    +dict field_status
    +str summary
  }
  class JoinCode {
    +str code_hash
    +str code_hint
    +datetime expires_at
    +int max_uses
    +int uses
    +bool requires_approval
    +JoinCodeStatus status
  }
  class JoinRequest {
    +JoinRequestStatus status
  }
  class Document {
    +str filename
    +DocumentFormat format
    +ImportMode import_mode
    +str sha256
    +DocumentStatus status
    +int progress_percent
  }
  class Requirement {
    +str source_req_id
    +str body
    +RequirementState state
    +RequirementOrigin origin
    +bool needs_review
    +list review_reasons
    +int current_version
  }
  class RequirementVersion {
    +int version_no
    +str body_snapshot
  }
  class Parser {
    <<abstract>>
    +parse(file_path) list~RawSegment~
  }
  class DOCXParser
  class PDFParser
  class Segmenter {
    +run(raw_segments) SegmentationResult
  }
  class LocalFileStorage {
    +stage(source, max_bytes) StagedFile
    +commit(staged, key)
    +discard(staged)
  }
  class BriefDrafter {
    +draft(sections) BriefValues
  }
  Project "1" --> "*" ProjectContext : versions
  Project "1" --> "*" Document
  Project "1" --> "*" JoinCode : optional scope
  JoinCode "1" --> "*" JoinRequest
  Document "1" --> "*" Requirement
  Requirement "1" *-- "*" RequirementVersion
  Parser <|-- DOCXParser
  Parser <|-- PDFParser
  Parser ..> Segmenter : sections
  BriefDrafter ..> ProjectContext : AI-drafted fields
```

#### Figure 6: S2 sequence — document analysis run: embed, candidates, classify (US-05, US-07)

```mermaid
sequenceDiagram
  autonumber
  participant Q as Redis (Celery)
  participant T as core/tasks.py
  participant O as services/analysis_orchestrator.py
  participant CX as context/service.py
  participant E as embeddings/store.py
  participant C as embeddings/candidates.py
  participant CL as classification/tasks.py + Classifier
  participant L as LLMClient → FallbackTransport
  participant DB as PostgreSQL + pgvector
  Q->>T: analysis.run_document(document_id)
  T->>O: start_document_run()
  O->>CX: ensure_analysis_allowed(project)
  alt project in setup
    CX-->>O: ProjectInSetupError (409 project_in_setup)
  end
  O->>DB: INSERT AnalysisRun (scope document, running)
  O->>E: embed_document(document_id, embedder)
  E->>DB: Embedding rows (384-d, model_version)
  O->>C: generate_candidates(threshold, rule signals)
  C->>DB: CandidatePair rows (pending)
  loop each pending pair (analysis.classify_pair)
    T->>CL: classify_pair_in_run_task(run_id, pair_id)
    CL->>CL: BudgetGuard check, ContextPackBuilder.build()
    CL->>L: send(system, user)
    alt Gemini unavailable
      L->>L: fall back to Groq
    end
    L-->>CL: JSON reply
    CL->>CL: validate schema (retry ≤ 3, then pair failed)
    CL->>DB: Finding(category, confidence, rationale, context_version)
    CL->>O: record(run, outcome)
  end
  O->>T: analysis.after_run(run_id)
  T->>O: after_run(): rule checks, auto issues, graph delta, notifications
  O->>Q: events.analysis_completed → WebSocket
```

#### Figure 7: S2 class diagram — detection engine (embeddings, candidates, classification, LLM transports)

```mermaid
classDiagram
  direction LR
  class AnalysisRun {
    +AnalysisScope scope
    +UUID subject_id
    +AnalysisRunStatus status
    +int pairs_total
    +int pairs_done
    +int pairs_failed
    +int llm_calls
  }
  class Embedding {
    +vector vector
    +str model_version
  }
  class CandidatePair {
    +float similarity_score
    +ClassificationStatus classification_status
    +int attempts
    +str last_error
  }
  class Finding {
    +FindingCategory category
    +float confidence
    +str rationale
    +FindingStatus status
    +Severity severity
    +str source
    +int context_version
    +dict original_ai_output
  }
  class Embedder {
    <<interface>>
    +embed(texts)
  }
  class SentenceTransformerEmbedder
  class HashingEmbedder
  class Classifier {
    +classify_pair(a, b)
    +classify_single(r)
  }
  class LLMClient {
    +complete_text(system, user)
    +complete_json(...)
  }
  class LLMTransport {
    <<interface>>
    +send(system, user) str
  }
  class GeminiTransport
  class GroqTransport
  class AnthropicTransport
  class FallbackTransport {
    +primary
    +backup
  }
  class FakeTransport
  class ContextPackBuilder {
    +build(project) ContextPack
  }
  class BudgetGuard {
    <<interface>>
  }
  class RedisBudget
  class CountingBudget
  class UnlimitedBudget
  AnalysisRun "1" --> "*" Finding
  CandidatePair "1" --> "*" Finding
  Embedder <|.. SentenceTransformerEmbedder
  Embedder <|.. HashingEmbedder
  Embedder ..> Embedding
  Classifier --> LLMClient
  Classifier ..> ContextPackBuilder
  LLMClient --> LLMTransport
  LLMTransport <|.. GeminiTransport
  LLMTransport <|.. GroqTransport
  LLMTransport <|.. AnthropicTransport
  LLMTransport <|.. FallbackTransport
  LLMTransport <|.. FakeTransport
  FallbackTransport o-- LLMTransport
  BudgetGuard <|.. RedisBudget
  BudgetGuard <|.. CountingBudget
  BudgetGuard <|.. UnlimitedBudget
```

#### Figure 8: S3 sequence — post a requirement, live analysis, result card and live-map delta (US-30, US-31, US-14)

```mermaid
sequenceDiagram
  autonumber
  actor C as Contributor
  participant UI as ComposerPage.tsx
  participant API as api/intake.py
  participant PO as intake/posts.py
  participant O as analysis_orchestrator.py
  participant Q as Redis (Celery, high-priority queue)
  participant IN as embeddings/incremental.py
  participant CL as classification (classify_pair / classify_requirement)
  participant RC as classification/result_card.py
  participant GD as graph/deltas.py
  participant M as MapPage.tsx (every open map)
  C->>UI: fill EARS slots (GET /composer/templates)
  UI->>API: POST /channels/{c}/requirement-posts
  API->>PO: post_requirement(fields)
  PO->>PO: Requirement(state Proposed, owner = author), Message(kind requirement_post)
  PO->>O: queue_requirement_run(requirement)
  O->>Q: analysis.run_requirement(run_id)
  API-->>UI: 201 RequirementPostRead
  Q->>O: start_requirement_run()
  O->>IN: candidates_for_requirement() (top-k neighbours)
  O->>Q: classify_pair / check_requirement tasks
  Q->>CL: classify each pending pair + single check
  CL-->>O: record(outcome) … run done
  O->>Q: analysis.after_run
  Q->>O: after_run()
  O->>GD: run_finished(run) → publish(GraphDelta)
  GD-->>M: graph.delta event (revision n+1) + narrator sentence
  O->>RC: publish_card(run)
  RC-->>UI: analysis_card message in the thread
  alt delta does not follow the held revision
    M->>API: GET /projects/{p}/graph (re-fetch snapshot)
  end
```

#### Figure 9: S3 class diagram — composer, lifecycle, ownership, review and live map

```mermaid
classDiagram
  direction LR
  class RequirementDraft {
    +UUID author_id
    +dict fields
  }
  class EarsTemplateSpec {
    +EarsTemplate template
    +list slots
    +render(values) str
  }
  class EarsTemplate {
    <<enumeration>>
    UBIQUITOUS EVENT_DRIVEN STATE_DRIVEN
    UNWANTED_BEHAVIOUR OPTIONAL_FEATURE FREE_TEXT
  }
  class Requirement {
    +RequirementState state
    +UUID owner_id
    +str req_type
    +str priority
    +dict composer_fields
    +int signed_off_version
  }
  class RequirementTransition {
    +RequirementState from_state
    +RequirementState to_state
    +int version
    +bool accepted_risk
  }
  class OwnershipRequest {
    +str status
    +str note
  }
  class FindingReview {
    +str action
    +FindingStatus from_status
    +FindingStatus to_status
    +FindingCategory to_category
  }
  class Clarification {
    +str question
    +str resolution
    +UUID message_id
  }
  class Message {
    +MessageKind kind
    +str body
    +dict payload
  }
  class NodePosition {
    +float x
    +float y
  }
  class Change {
    <<graph/deltas.py>>
  }
  class RedisBudget {
    <<BudgetGuard>>
  }
  EarsTemplateSpec --> EarsTemplate
  RequirementDraft ..> EarsTemplateSpec
  Requirement "1" --> "*" RequirementTransition
  Requirement "1" --> "*" OwnershipRequest
  Requirement "1" --> "0..1" NodePosition
  Requirement ..> Message : origin_message
  FindingReview --> Finding
  Clarification --> Finding
  Change ..> Requirement : node / edge
```

#### Figure 10: S4 sequence — change request: open, consequence checks, reviews and merge (US-33, US-34, US-35)

```mermaid
sequenceDiagram
  autonumber
  actor P as Proposer
  actor R as Required reviewer (owner)
  actor M as Member with rcr.merge
  participant API as api/change_requests.py
  participant CI as intake/change_intake.py
  participant CT as consequences/tasks.py
  participant CK as checks.run_checks / delta.build_delta / risk.assess
  participant RP as services/reviews.py (ReviewPolicy)
  participant AG as services/agreement.py (AgreementGuard)
  participant CR as services/change_requests.py
  participant DB as PostgreSQL
  P->>API: POST /requirements/{r}/change-requests {proposed_body, reason, resolves}
  API->>CI: open_change_request()
  CI->>DB: ChangeRequest(base_version, proposal_revision 1) + revision row
  CI->>RP: request() → ReviewRequest rows (owners required)
  CI->>CT: queue_checks(change_request_id)
  API-->>P: 201 RCR-n
  CT->>CK: build_report(): probe proposed text, ImpactAnalyzer, findings delta, risk
  CK->>DB: ConsequenceReport(risk_level, affected, checks, findings_delta, narrative)
  R->>API: POST /change-requests/{c}/reviews {decision approve}
  API->>RP: review() (own approval never counts)
  M->>API: POST /change-requests/{c}/merge
  API->>CR: merge()
  CR->>AG: unmet(change_request)
  alt rules not met / checks stale / base moved
    AG-->>CR: [Unmet…]
    CR-->>M: 409 with unmet reasons
  else all met
    CR->>DB: RequirementVersion n+1, close linked issues, others → needs_update
    CR-->>M: 200 merged
  end
```

#### Figure 11: S4 class diagram — issues, change requests, reviews and consequence reports

```mermaid
classDiagram
  direction LR
  class Issue {
    +int number
    +str title
    +str status
    +bool auto
    +list labels
  }
  class IssueRequirement
  class IssueAssignee
  class Comment {
    +str subject_type
    +str body
  }
  class ChangeRequest {
    +int number
    +str kind
    +str status
    +int base_version
    +int proposal_revision
    +str proposed_body
    +int merged_version
  }
  class ChangeRequestRevision {
    +int revision
    +str proposed_body
  }
  class ChangeRequestIssue
  class ReviewRequest {
    +bool required
    +str reason
  }
  class Review {
    +str decision
    +int proposal_revision
    +int reviewed_base_version
  }
  class ReviewComment {
    +str field
    +int start_offset
    +int end_offset
  }
  class ConsequenceReport {
    +str risk_level
    +list risk_reasons
    +list affected
    +list checks
    +dict findings_delta
    +dict narrative
    +bool is_stale
  }
  class ImpactAnalyzer {
    +analyse(requirement, kind) Impact
  }
  class ReviewPolicy {
    +reviewers(cr) list~Wanted~
    +request(cr) list~ReviewRequest~
  }
  class AgreementGuard {
    +approved_by_policy(cr) bool
    +unmet(cr) list~Unmet~
  }
  class ConflictIssueOpener {
    +on_run(run)
    +qualifies(finding, owners) bool
  }
  Issue "1" *-- "*" IssueRequirement
  Issue "1" *-- "*" IssueAssignee
  Issue "1" --> "*" Comment
  ChangeRequest "1" *-- "*" ChangeRequestRevision
  ChangeRequest "1" --> "*" ReviewRequest
  ChangeRequest "1" --> "*" Review
  Review "1" *-- "*" ReviewComment
  ChangeRequest "1" --> "*" ConsequenceReport
  ChangeRequest "*" -- "*" Issue : ChangeRequestIssue
  ReviewPolicy ..> ReviewRequest
  AgreementGuard ..> ChangeRequest
  ConflictIssueOpener ..> Issue
  ImpactAnalyzer ..> ConsequenceReport
```

#### Figure 12: S5 sequence — AI suggestions with feedback, pre-filled change request, notifications (US-45, US-38)

```mermaid
sequenceDiagram
  autonumber
  participant O as after_run()
  participant ST as suggestions/tasks.py
  participant SS as suggestions/service.py
  participant L as LLMClient
  participant N as notifications (hooks + NotificationService)
  actor OW as Requirement owner
  participant API as api/suggestions.py
  participant FS as intake/from_suggestion.py
  participant CI as intake/change_intake.py
  O->>ST: for_run(run) → enqueue(suggestion_id)
  O->>N: hooks.results_for_run(run)
  N-->>OW: Notification + bell count (WebSocket)
  ST->>SS: generate_task → generate(suggestion_id, llm)
  SS->>SS: examples(project, category) if use_feedback_examples
  SS->>L: prompt with finding, context pack, examples
  L-->>SS: SuggestionOutput (up to 3 options)
  SS-->>OW: suggestion_ready event
  OW->>API: GET /findings/{f}/suggestions
  OW->>API: POST /suggestions/{s}/feedback {action: prefer / accepted / accepted_edited, option_index, final_text}
  API->>SS: record_feedback() (append-only SuggestionFeedback)
  alt accepted
    SS->>FS: accepted_suggestion() → refuse_placeholders(text)
    FS->>CI: open_change_request(prefilled, source_suggestion_id)
    CI-->>OW: RCR-n pre-filled, checks queued
  end
```

#### Figure 13: S5 class diagram — suggestions, notifications, decision rules, rule checks, baselines, lint

```mermaid
classDiagram
  direction LR
  class Suggestion {
    +str category
    +str status
    +list options
    +str model
    +int context_version
  }
  class SuggestionFeedback {
    +str action
    +int option_index
    +str final_text
    +int expert_rating
  }
  class Notification {
    +str kind
    +str subject_type
    +dict payload
    +datetime read_at
  }
  class NotificationService {
    +notify(...)
    +inbox(user)
    +unread_counts(user_id)
    +mark_read(user_id, ids)
  }
  class DecisionRule {
    +int priority
    +str match_category
    +bool match_protected
    +str owner_kind
    +list required_reviewers
  }
  class DecisionRuleEngine {
    +resolve(project_id, facts) Decision
    +sentence(project, decision, facts) str
  }
  class Facts
  class Decision
  class RequirementAttribute {
    +str entity
    +str metric
    +float value
    +str unit
    +str comparison
    +bool negated
  }
  class AttributeExtractor
  class RuleChecker {
    +check(requirement) list~Finding~
    +check_all(...)
  }
  class Baseline {
    +str label
    +int baseline_revision
    +int requirement_count
  }
  class BaselineItem {
    +int version_no
    +str state
    +str body
  }
  class LintResult {
    +list issues
    +int score
    +Quality quality
  }
  Suggestion "1" *-- "*" SuggestionFeedback
  NotificationService ..> Notification
  DecisionRuleEngine ..> DecisionRule
  DecisionRuleEngine ..> Facts
  DecisionRuleEngine ..> Decision
  AttributeExtractor ..> RequirementAttribute
  RuleChecker ..> RequirementAttribute
  Baseline "1" *-- "*" BaselineItem
```

#### Figure 14: S6 sequence (a) — generate, review, check and publish the updated SRS, then export it (US-61, US-41, US-59)

```mermaid
sequenceDiagram
  autonumber
  actor BA as BA / PM (srs.generate, srs.publish)
  participant UI as SrsPage.tsx (ReadinessCard, SectionReview)
  participant API as api/srs.py
  participant GEN as srs/generator.py
  participant RD as srs/readiness.py
  participant Q as Celery (suggestions queue)
  participant SEC as classification/srs_sections.py
  participant FID as srs/fidelity.py
  participant SV as srs/service.py
  participant EX as export (template, srs_docx, srs_pdf, open_items)
  participant DB as PostgreSQL
  BA->>UI: Generate updated SRS
  UI->>API: POST /projects/{p}/srs {baseline_id, override_reason}
  API->>GEN: create_draft()
  GEN->>RD: check(requirement_ids) → blocking checks
  alt blocking checks and no override reason
    GEN-->>UI: 409 not_ready
  else ready, or PM override with reason
    GEN->>DB: SrsDocument(generating, frozen requirements) + SrsSection per outline + AuditLog
    API->>Q: enqueue suggestions.srs_generate(srs_id)
  end
  Q->>GEN: generate(srs_id, llm)
  loop each narrative section
    GEN->>SEC: write_section(spec, values, context pack)
    SEC-->>GEN: SectionDraft, or SectionUnavailable → template text
  end
  GEN-->>UI: srs.draft_ready (WebSocket)
  BA->>API: PATCH /srs/{id}/sections/{key} (accept, edit or regenerate)
  BA->>API: POST /srs/{id}/fidelity
  API->>FID: check() → every requirement quoted once, verbatim
  BA->>API: POST /srs/{id}/publish
  API->>SV: publish() → all sections accepted, fidelity re-checked
  SV->>DB: version_label v1.n, status published, AuditLog(SRS_PUBLISHED)
  BA->>API: GET /srs/{id}/export (format docx, pdf or md)
  API->>EX: srs_markdown() → render
  EX-->>BA: file
  BA->>API: GET /srs/{id}/open-items (md, pdf or json)
```

#### Figure 15: S6 sequence (b) — link two requirements, written change log and map delta (US-53, US-55, US-50)

```mermaid
sequenceDiagram
  autonumber
  actor U as Member (req.link)
  participant DP as DiscussionPanel.tsx
  participant API as api/social.py
  participant SO as services/social.py
  participant CL as graph/changelog.py
  participant NR as graph/narrator.py
  participant GD as graph/deltas.py
  participant DB as PostgreSQL
  participant M as MapPage.tsx + ChangesPanel.tsx
  U->>DP: choose target and kind (depends on / refines / related to)
  DP->>API: POST /requirements/{r}/links
  API->>SO: add_link(source, target, kind)
  SO->>DB: RequirementLink + AuditLog(LINK_ADDED), commit
  SO->>NR: linked(actor, a, LINK_WORDS[kind], b)
  SO->>GD: publish(Change(new_links, sentences, kind=link))
  GD->>CL: record(project, kind, sentence, node_ids, edge_ids)
  CL->>DB: GraphEvent(revision, sentence, counts)
  GD-->>M: graph.delta → new edge drawn, Changes panel shows the sentence
  U->>API: PUT /requirements/{r}/vote {stance}
  API->>SO: set_vote() → tally()
```

#### Figure 16: S6 class diagram — updated SRS, exports, severity, compliance, timeline, feedback, discussion and change log

```mermaid
classDiagram
  direction TB
  class SrsDocument {
    +int baseline_revision
    +str version_label
    +str status
    +list requirements
    +list readiness
    +str override_reason
    +dict open_items
    +dict fidelity_report
    +int llm_calls
  }
  class SrsSection {
    +str key
    +str kind
    +str body
    +str source
    +str status
    +int regenerations
  }
  class Check {
    <<srs/readiness.py>>
    +str key
    +int count
    +ok() bool
  }
  class FidelityReport {
    <<srs/fidelity.Report>>
    +bool passed
    +list failures
  }
  class OpenItems {
    <<export/open_items.py>>
    +to_markdown()
  }
  class Finding {
    +Severity severity
    +str severity_source
    +str severity_proposed
    +str severity_reason
  }
  class Proposal {
    <<classification/severity.py>>
    +Severity severity
    +str reason
  }
  class Requirement {
    +bool is_protected
    +str protection_reason
    +datetime protected_at
  }
  class Queue {
    <<services/compliance.py>>
    +list items
  }
  class Entry {
    <<services/timeline.py>>
    +str kind
    +datetime at
  }
  class FeedbackReport {
    <<classification/feedback_loop.Report>>
    +list categories
    +list patterns
  }
  class Vote {
    +str stance
  }
  class RequirementLink {
    +str kind
  }
  class GraphEvent {
    +int revision
    +str kind
    +str sentence
  }
  SrsDocument "1" *-- "*" SrsSection
  SrsDocument ..> Check : readiness
  SrsDocument ..> FidelityReport : checked by
  SrsDocument ..> OpenItems : beside
  Proposal ..> Finding : proposes severity
  Queue o-- Requirement : protected
  Entry ..> Requirement : history of
  FeedbackReport ..> Finding : dismissals
  Requirement "1" --> "*" Vote
  Requirement "1" --> "*" RequirementLink : source
  GraphEvent ..> Requirement : node ids
```

#### Figure 17: S7 sequence — release: deploy on every push to main (deploy-azure.yml, PR #119)

```mermaid
sequenceDiagram
  autonumber
  actor Dev as Developer
  participant GH as GitHub (main)
  participant CI as Actions: Backend CI, Frontend CI, E2E
  participant DA as Actions: Deploy (Azure VM)
  participant VM as Azure VM (~/rcd)
  participant DC as Docker Compose (prod)
  participant MG as migrate service (entrypoint.sh)
  participant CD as Caddy (TLS)
  Dev->>GH: merge PR into main
  GH->>CI: push event → lint, mypy, pytest, Vitest, Playwright
  GH->>DA: push event (paths-ignore docs/**, *.md)
  DA->>VM: ssh (VM_SSH_KEY, known_hosts)
  VM->>VM: git fetch origin main, then git reset --hard SHA
  VM->>DC: up -d --build --remove-orphans
  DC->>MG: alembic upgrade head, then exit 0
  DC->>DC: start db, redis, backend (uvicorn), worker, beat, frontend
  DC->>CD: serve SPA, proxy /api/*, /ws, /health → backend:8000
  loop up to 30 × 10 s
    DA->>CD: GET https://VM_HOST/health/ready
  end
  CD-->>DA: 200 ready
```

#### Figure 18: S7 class diagram — runtime configuration and health checks the release relies on

```mermaid
classDiagram
  direction LR
  class Settings {
    <<pydantic BaseSettings>>
    +Environment environment
    +str database_url
    +str redis_url
    +SecretStr jwt_secret
    +int max_upload_size_mb = 25
    +int signup_attempts_per_minute
    +int login_attempts_per_minute
    +str llm_provider
    +SecretStr gemini_api_key
    +SecretStr groq_api_key
    +list cors_allowed_origins
    +int access_token_expire_minutes = 60
  }
  class Environment {
    <<enumeration>>
    DEVELOPMENT TEST STAGING PRODUCTION
  }
  class HealthRoutes {
    <<api/health.py>>
    +liveness() GET /health
    +readiness() GET /health/ready
  }
  class celery_app {
    <<core/celery_app.py>>
    +tasks documents.process
    +tasks analysis.*
    +beat join_codes.expire
  }
  class RequestContextMiddleware
  class MaxBodySizeMiddleware
  class JsonFormatter
  Settings --> Environment
  HealthRoutes ..> Settings : DB and Redis checks
  celery_app ..> Settings
  RequestContextMiddleware ..> JsonFormatter : request id in logs
```
