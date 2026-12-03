# Features Overview

**All 61 User Stories — ID, Priority, Points, Sprint, Epic, Owners, Status**

| | |
|---|---|
| **Source** | [`IT314_RCD_Product_Backlog_v5.md`](../planning/v5/IT314_RCD_Product_Backlog_v5.md) (v3.4, 61 stories) and [`IT314_RCD_Epics_v5.md`](../planning/v5/IT314_RCD_Epics_v5.md) (15 epics) |
| **Points** | **284 total · 224 scheduled** in Sprints 1–6 (37 · 38 · 37 · 37 · 38 · 37) · 60 deferred · US-23 is an outcome story with no points |
| **Priorities (points)** | Must 168 · Should 74 · Could 42 |
| **Status legend** | ✅ merged to `main` (merged PRs in brackets) · ⏸ deferred (post-MVP or cut in rev. 3–5). Status reflects `main` at `782fad8` (#157, the last merge before the 3 Dec 2026 deadline), checked 3 Dec 2026 |
| **Delivered on `main`** | All 48 scheduled stories are merged to `main` (224 points). The 13 deferred stories (60 points) were not built |

---

## 1. Feature List

| ID | Feature | Priority | Pts | Sprint | Epic | Owners | Trace | Status |
|---|---|---|---|---|---|---|---|---|
| US-01 | Upload SRS Document into a Project | Must | 5 | S1 | EP-02 | Parth (API), Pranshu (UI) | FR-01, FR-02, FR-04, FR-54 | ✅ on `main` (#7, #26, #37) |
| US-02 | Automatic Requirement Extraction | Must | 5 | S1 | EP-02 | Bansil | FR-03, FR-04 | ✅ on `main` (#8) |
| US-03 | Track Long-Running Analysis Progress | Must | 3 | S1 | EP-02 | Dhavni didi (Celery), Pranshu (UI) | Operational (supports FR-03–FR-17), FR-52 | ✅ on `main` (#43) |
| US-04 | View Extracted Requirements List | Must | 3 | S1 | EP-02 | Parth (API), Pranshu (UI) | FR-03, FR-05, FR-60 | ✅ on `main` (#26, #37) |
| US-05 | Detect Requirement Issues (5-Category Classification) | Must | 13 | S2 | EP-03 | Keval (classification), Heet (embeddings, candidates), Abhyudit (accuracy) | FR-07–FR-12, FR-15, DR-07, DR-09, DR-10 | ✅ on `main` (#42, #46, #52, #58) |
| US-06 | Tune Detection Thresholds per Project | Should | 5 | S5 | EP-03 | Heet (threshold preview, re-analysis), Keval, Affan (settings page) | FR-10, FR-16, FR-17, NFR-18 | ✅ on `main` (#101, #103) |
| US-07 | Explain Findings with Confidence Score & Context | Must | 5 | S2 | EP-03 | Keval, Abhijeet (findings UI) | FR-13, FR-14, NFR-17 | ✅ on `main` (#42, #59) |
| US-08 | Assign Severity to Flagged Issues | Should | 3 | S6 | EP-04 | Abhyudit (backend and UI) | FR-42 | ✅ on `main` (#106) |
| US-09 | Generate Clarification Questions | Must | 5 | S3 | EP-04 | Madhav | FR-22, FR-23 | ✅ on `main` (#60) |
| US-10 | Suggest Resolutions & Human Review of Findings | Must | 5 | S3 | EP-04 | Affan (review state, protected guard, review UI), Parth (review and lifecycle tables) | FR-18–FR-21 | ✅ on `main` (#63, #69) |
| US-11 | Change-Impact Analysis Engine | Must | 8 | S4 | EP-05 | Heet (impact analysis, relationship queries) | FR-24, FR-25 | ✅ on `main` (#80, #82) |
| US-12 | Maintain Requirement Version History | Must | 3 | S4 | EP-05 | Affan (backend and UI) | FR-26, DR-08 | ✅ on `main` (#74) |
| US-13 | View Requirements Quality Dashboard | Must | 5 | S5 | EP-06 | Abhyudit (aggregation and dashboard) | FR-27, FR-28, FR-42 | ✅ on `main` (#90) |
| US-14 | Live Requirements Map | Must | 8 | S3 | EP-15 | Dhavni didi (graph revisions, deltas, narrator, positions), Abhijeet (map UI, changes feed, applying live deltas on the map) | FR-29, FR-84, NFR-32, NFR-33 | ✅ on `main` (#36, #61, #63, #71) |
| US-15 | Dismiss / Resolve a Flag (Feedback Loop) | Should | 3 | S6 | EP-04 | Keval (feedback loop and view), Pranshu (AI feedback API) | FR-18, NFR-22 | ✅ on `main` (#107, #128) |
| US-16 | Export Issue, Impact and Consequence Reports | Should | 5 | — | EP-06 | — | FR-30 | ⏸ Deferred |
| US-17 | Receive Executive / ROI Summary Report | Could | 5 | — | EP-09 | — | — | ⏸ Deferred |
| US-18 | Protect Compliance-Critical Requirements | Should — conditional | 5 | S6 | EP-07 | Abhijeet (backend), Dhavni didi (compliance UI) | FR-21, FR-36, NFR-13, DR-05, DR-12 | ✅ on `main` (#116, #118) |
| US-19 | Authenticate via JWT (Sign-Up Only with a Code, SSO Later) | Must | 5 | S1 | EP-01 | Parth (backend), Pranshu (login UI) | FR-37, FR-38, NFR-11, NFR-12 | ✅ on `main` (#26, #37, #45) |
| US-20 | Documented REST API for Third-Party Integration | Could | 8 | — | EP-09 | — | — | ⏸ Deferred |
| US-21 | Integrate with Jira / Confluence / GitHub | Could | 8 | — | EP-09 | — | — | ⏸ Deferred |
| US-22 | Validate Flagged Output and Workspace Flows with Low-Fidelity Previews | Could | 3 | S2 | EP-08 | Abhyudit, Affan (sessions), Abhijeet (prototypes) | FR-31, NFR-15, NFR-31 | ✅ on `main` (#56 (sessions: docs/usability/s2-sessions.md)) |
| US-23 | Capture End-Customer Feedback Trends (Outcome) | Won't | N/A | — | EP-09 | — | — | ⏸ Deferred |
| US-24 | Create a Workspace and Projects | Must | 3 | S1 | EP-10 | Parth (backend), Abhijeet (UI) | FR-43, FR-46, FR-47 | ✅ on `main` (#26, #39) |
| US-25 | Join a Workspace with a Code or Invite Link | Must | 5 | S1 | EP-10 | Madhav (backend), Abhijeet (UI) | FR-44, FR-77, NFR-35 | ✅ on `main` (#40, #39) |
| US-26 | Remove Members, Change Roles, Leave a Workspace | Must | 3 | S2 | EP-10 | Parth (backend), Abhijeet (UI) | FR-45, FR-49, NFR-27 | ✅ on `main` (#47, #59) |
| US-27 | Enforce Roles and Permissions | Must | 5 | S1 | EP-10 | Parth (backend), Affan (permission tests) | FR-38, FR-48, NFR-11, NFR-27 | ✅ on `main` (#26, #38) |
| US-28 | Create and Manage Channels | Must | 3 | S2 | EP-10 | Madhav (backend), Pranshu (UI) | FR-50 | ✅ on `main` (#50, #57) |
| US-29 | Real-Time Messaging with Threads and Mentions | Must | 8 | S2 | EP-10 | Dhavni didi (WebSocket, event bus), Pranshu (chat UI) | FR-51, FR-52, NFR-24 | ✅ on `main` (#51, #57) |
| US-30 | Requirement Composer with EARS Templates | Must | 5 | S3 | EP-11 | Pranshu (backend and composer UI) | FR-55, FR-60, FR-81, DR-15, DR-18 | ✅ on `main` (#68) |
| US-31 | Live Analysis of a Posted Requirement | Must | 8 | S3 | EP-11 | Heet (incremental retrieval, similar hints), Keval (classification, budget, result card), Abhyudit (requirement runs) | FR-56, FR-57, NFR-25, NFR-28 | ✅ on `main` (#62, #64, #65, #70) |
| US-32 | Suggest Requirements Detected in Chat (Opt-In) | Should | 5 | — | EP-11 | — | FR-58, NFR-30, DR-15 | ⏸ Deferred |
| US-33 | Open a Change Request (Change Editor) | Must | 5 | S4 | EP-12 | Bansil (intake, change editor, diff view), Heet (change-request API client), Pranshu (change-request list and page) | FR-62, FR-89, DR-14 | ✅ on `main` (#76, #79, #80) |
| US-34 | Consequence Checks for a Change Request | Must | 8 | S4 | EP-12 | Madhav (checks, findings delta, risk, Checks tab), Keval (narrative) | FR-24, FR-25, FR-63, FR-64, FR-88, NFR-26, DR-16 | ✅ on `main` (#73, #77) |
| US-35 | Review and Merge | Must | 5 | S4 | EP-12 | Heet (reviews, review requests, Reviews tab), Parth (merge, needs-update, agreement guard), Affan (merge box) | FR-21, FR-65, FR-66, FR-88, DR-04 | ✅ on `main` (#72, #74, #81, #83, #88) |
| US-36 | Owners, Stakeholder Groups and Ownership Requests | Should | 3 | S3 | EP-11 | Bansil (backend and UI) | FR-59, DR-11 | ✅ on `main` (#67) |
| US-37 | Requirement Lifecycle States | Must | 3 | S3 | EP-11 | Parth | FR-61, DR-13 | ✅ on `main` (#66) |
| US-38 | Inbox and Notifications | Must | 5 | S5 | EP-13 | Abhijeet (notifications backend), Dhavni didi (bell and inbox UI) | FR-69, FR-70 | ✅ on `main` (#87, #100) |
| US-39 | Notification Preferences and Email Digest | Could | 3 | — | EP-13 | — | FR-71 | ⏸ Deferred |
| US-40 | Baseline Snapshots and Comparison | Should | 5 | S5 | EP-14 | Pranshu (backend and UI) | FR-73, DR-08 | ✅ on `main` (#89) |
| US-41 | Export the Updated SRS (DOCX, PDF, Markdown) | Should | 5 | S6 | EP-14 | Bansil (DOCX, PDF, Markdown exporters), Pranshu (export API) | FR-74, FR-107, DR-02, DR-03 | ✅ on `main` (#107, #108) |
| US-42 | Requirement Activity Timeline | Should | 3 | S6 | EP-13 | Abhyudit (backend and UI) | FR-72, DR-06, DR-08 | ✅ on `main` (#106) |
| US-43 | Ask the Baseline (Q&A with Citations) | Could | 5 | — | EP-14 | — | FR-75, NFR-17 | ⏸ Deferred |
| US-44 | Requirements Health Analytics | Should | 5 | — | EP-06 | — | FR-76 | ⏸ Deferred |
| US-45 | AI Resolution Suggestions with Human Feedback | Must | 5 | S5 | EP-12 | Madhav (suggestion service and feedback), Keval (prompts), Abhyudit (suggestion panel), Bansil (change request from a suggestion) | FR-68, FR-94, NFR-36, DR-04, DR-20 | ✅ on `main` (#90, #95, #96, #97) |
| US-46 | Search Across the Workspace | Should | 3 | — | EP-10 | — | FR-53 | ⏸ Deferred |
| US-47 | Import Meeting Notes as Candidate Requirements | Could | 5 | — | EP-11 | — | — | ⏸ Deferred |
| US-48 | Link Requirements to Work Items | Should | 3 | — | EP-12 | — | FR-67 | ⏸ Deferred |
| US-49 | Custom Roles and Permission Sets | Should | 3 | S2 | EP-10 | Parth (backend), Abhijeet (UI) | FR-78, FR-79 | ✅ on `main` (#47, #59) |
| US-50 | Map Preview Layer and Time Slider | Should | 5 | S6 | EP-15 | Dhavni didi (preview layer, revisions, history), Heet (time slider) | FR-85 | ✅ on `main` (#114, #111) |
| US-51 | Live Lint, Similar Hints, Pre-Flight Check and AI Wording | Should | 5 | S5 | EP-11 | Keval (lint engine, pre-flight, AI wording), Pranshu (authoring-aids API, lint tests), Bansil (authoring panel, composer wiring) | FR-82, FR-83, FR-93, NFR-34, DR-07, DR-18 | ✅ on `main` (#89, #96, #97) |
| US-52 | Requirement Issues and Auto Conflict Issues | Must | 5 | S4 | EP-12 | Dhavni didi (auto conflict issues, issues client), Abhijeet (issue API, list, page, comments) | FR-86, FR-87, SX-18 | ✅ on `main` (#71, #78, #86) |
| US-53 | Discussion, Votes, Watch and Links | Should | 3 | S6 | EP-11 | Affan (backend and UI) | FR-80, FR-90, FR-91, DR-17, DR-19 | ✅ on `main` (#122) |
| US-54 | Structural Change Requests and Counter-Proposals | Could | 5 | — | EP-12 | — | FR-92 | ⏸ Deferred |
| US-55 | Written Change Log and Summaries for the Map | Should | 3 | S6 | EP-15 | Heet (change-log backend, Changes panel), Abhijeet (changes API, change-summary route, change kinds), Keval (summary paragraph) | FR-95, FR-96 | ✅ on `main` (#110, #113, #116, #111, #128) |
| US-56 | Raise a Concern (Human-Raised Findings) | Must | 3 | S4 | EP-04 | Abhyudit (backend and UI) | FR-97, DR-21 | ✅ on `main` (#84) |
| US-57 | Decision Rules and Decision Owners per Project | Must | 3 | S5 | EP-12 | Parth (rules engine), Affan (decision owners, rules tab, project settings) | FR-65, FR-100, DR-23 | ✅ on `main` (#91, #98) |
| US-58 | Rule-Based Cross-Checks for Conflicts the Similarity Filter Misses | Must | 5 | S5 | EP-03 | Heet (attribute index, rule checks), Keval (attribute extraction), Abhyudit (recall measurement) | FR-101, NFR-37, DR-21 | ✅ on `main` (#97, #101, #103, #110) |
| US-59 | Open-Items Report Beside the Approved Baseline | Should | 2 | S6 | EP-14 | Abhyudit | FR-74, FR-102, DR-22 | ✅ on `main` (#106) |
| US-60 | Project Context Required Before Analysis | Must | 3 | S1 | EP-10 | Bansil (context service, SRS draft of the brief), Abhijeet (setup wizard UI), Keval (context pack in prompts) | FR-47, FR-103, FR-104, FR-105, NFR-39, DR-24 | ✅ on `main` (#27, #39) |
| US-61 | Generate the Updated SRS with the LLM and Review It | Must | 5 | S6 | EP-14 | Bansil (generator, readiness, fidelity check, publishing), Pranshu (SRS API), Keval (section prompts, section review, SRS screen) | FR-106, FR-107, NFR-38, DR-25 | ✅ on `main` (#107, #108, #128, #129) |

### 1.1 Changes after Sprint 6 (final push, 30 Nov – 2 Dec 2026)

No new stories were added. These PRs hardened or extended delivered stories; the full list is in
[`history.md`](history.md#sprint-7--release-and-final-push-30-nov--2-dec-2026).

| Stories | Change | PRs |
|---|---|---|
| US-05, US-07, US-31 | Hybrid candidates (ADR-35), one-vs-many classification (ADR-34), hand-off check for Dependent (ADR-36), pair prompt v6, group prompt v3, single prompt v3; first live-model accuracy ([`eval/reports/accuracy_hybrid.md`](../../eval/reports/accuracy_hybrid.md)) | #136, #137, #143, #144, #148, #149, #151, #152, #153 |
| US-10, US-35, US-37 | Approvals and lifecycle moves bound to the reviewed revision (FR-98) | #134, #136 |
| US-03, US-31 | Interrupted analysis recovered; each pair or single check counted once | #134 |
| US-14, US-50 | Map snapshot cached per revision (ADR-32), graph performance | #138 |
| US-13 | Every dashboard number opens on exactly the rows it counted; project overview tiles | #140 |
| US-19, US-25, US-27 | Role-bypass fix, response hardening; optional open sign-up with e-mail verification (ADR-37, off by default); join link on the account page | #146, #147, #156 |
| US-49, US-26 | Per-member permission overrides (migration `0014`) | #141 |
| US-61 | SRS access audited, discard wins over an in-flight generation, fidelity matched per printed ID; archiving an old SRS | #132, #141 |
| US-29, US-38 | Paged threads and message links by id; unread counts; inbox redesign | #141, #153, #154 |
| — | UI redesign (slate surfaces) and CohereSpace branding; deployment gated on CI | #132, #139, #155, #157 |
| — | Coverage work: frontend and backend white-box tests; measured results on `782fad8` in [`docs/testing/`](../testing/README.md) | #145, #150 |

## 2. MVP Scope Note

There are **two protected demo paths**; nothing on them is ever cut:

1. **Document path (CP1 → final):** US-60, US-01, US-02, US-05, US-09, then US-61 — context first, upload, extraction, issue detection, clarification, and at the end the updated SRS.
2. **Collaboration path (CP1 → CP2):** US-24, US-25, US-27, US-29, US-30, US-31, US-14, then US-52, US-56, US-33, US-34, US-35, US-57, US-45 — join with a code, write a requirement, see it analysed and appear on the live map, get an issue when it clashes, pick or edit an AI-suggested solution, propose the change, see its checks, review and merge.

The trust layer (US-56, US-57, US-58) is also never cut. If a checkpoint slips, cut in the order of [`IT314_RCD_Epics_v5.md` §5](../planning/v5/IT314_RCD_Epics_v5.md#5-cut-order-if-the-schedule-slips):

| Order | Cut | Points freed |
|---|---|---|
| 1 | US-53 Discussion, votes, watch, links | 3 |
| 2 | US-50 Map preview and time slider (live map remains) | 5 |
| 3 | US-49 Custom roles (defaults remain) | 3 |
| 4 | US-18 Compliance queue (the protected guard remains) | 5 |
| 5 | US-55 Change summaries (the one-line feed of US-14 remains) | 3 |
| 6 | US-15 Feedback loop view | 3 |
| 7 | US-42 Activity timeline | 3 |
| 8 | US-08 Severity overrides (system-proposed severity remains) | 3 |
| 9 | US-41 DOCX and PDF export (Markdown download in US-61 remains) | 5 |

**US-05 (issue detection) is the core value and is protected before any other feature.**

## 3. Deferred / Post-MVP Backlog

| ID | Story | Points | Why deferred |
|---|---|---|---|
| US-16 | Export Issue, Impact and Consequence Reports | 5 | Rev. 4: no new charts or exports until the core workflow is proven |
| US-17 | Executive / ROI Summary Report | 5 | Post-MVP (EP-09) |
| US-20 | Documented REST API for Third-Party Integration | 8 | Post-MVP (EP-09) |
| US-21 | Jira / Confluence / GitHub Integration | 8 | Post-MVP (EP-09) |
| US-32 | Suggest Requirements Detected in Chat (Opt-In) | 5 | Rev. 4 (privacy and cost; SX-04) |
| US-39 | Notification Preferences and Email Digest | 3 | No SMTP in the MVP (SX-21) |
| US-43 | Ask the Baseline (Q&A with Citations) | 5 | Rev. 2 |
| US-44 | Requirements Health Analytics | 5 | Rev. 4 |
| US-46 | Search Across the Workspace | 3 | Rev. 3; map search and table filters cover the MVP |
| US-47 | Import Meeting Notes as Candidate Requirements | 5 | Could; not scheduled |
| US-48 | Link Requirements to Work Items | 3 | Rev. 5, to make room for US-60 and US-61 (SX-33) |
| US-54 | Structural Change Requests and Counter-Proposals | 5 | Could; not scheduled |
| US-23 | End-Customer Feedback Trends | n/a | Outcome story, no development task |

The post-semester roadmap is [`IT314_RCD_Scope_Extension_v5.md` §12](../planning/v5/IT314_RCD_Scope_Extension_v5.md#12-extensions-after-this-semester).

## 4. Full Acceptance Criteria

Each story's card — As a / I want / So that, acceptance criteria, owners and trace — is in [`IT314_RCD_Product_Backlog_v5.md` §3](../planning/v5/IT314_RCD_Product_Backlog_v5.md#3-detailed-story-cards). This overview is a summary index; see `feature-deep-dive.md` for the stories on the protected demo paths.
