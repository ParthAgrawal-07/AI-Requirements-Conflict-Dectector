> Converted from the final-submission document `5_11_Not_Completed.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**Requirements Not Completed or Not Implemented**

Stories deferred by plan, functional and non-functional requirements not met, measurements not yet taken, and the plan to close them

| **Field** | **Value** |
|---|---|
| Document | 11 — Requirements Not Completed or Not Implemented |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | docs/engineering/project-status.md §3, feature-catalog.md §3, evidence/pull_requests.md, evidence/mutation_testing.md, load/reports/cp2.md, eval/reports/final.md, main @ 57d7906 (29 Nov 2026) |

## 1. Summary

| **Group** | **Stories** | **Points** | **Meaning** |
|---|---|---|---|
| Done on `main` | 48 | 224 | Every story scheduled in Sprints 1–6 (feature catalog ✅) |
| Deferred by plan | 13 | 60 | Never built: post-MVP or cut in plan revisions 2–5 |

**All 48 scheduled stories (224 points) are on main at 57d7906.** The last seven (US-08, US-15, US-18, US-41, US-42, US-59, US-61) and the remainder of US-50 and US-55 were merged on 29 Nov 2026. What is not complete is therefore (a) the 13 stories deferred by plan, (b) the requirements that only those stories would have met, and (c) a set of non-functional targets and measurements that are not met or were never taken (§4). `project-status.md` §3 is the team's own list; this document follows it and adds what the evidence shows.


Figure 1: Status of the 61 user stories on main @ 57d7906

## 2. Deferred by Plan (Not Implemented)

These were deliberately left out of the MVP. Reasons come from `feature-catalog.md` §3.

| **Story** | **Title** | **Points** | **Why deferred** |
|---|---|---|---|
| US-16 | Export Issue, Impact and Consequence Reports | 5 | Rev. 4: no new charts or exports until the core workflow is proven |
| US-17 | Executive / ROI Summary Report | 5 | Post-MVP (EP-09) |
| US-20 | Documented REST API for Third-Party Integration | 8 | Post-MVP (EP-09) |
| US-21 | Jira / Confluence / GitHub Integration | 8 | Post-MVP (EP-09) |
| US-23 | End-Customer Feedback Trends | n/a | Outcome story, no development task |
| US-32 | Suggest Requirements Detected in Chat (Opt-In) | 5 | Rev. 4 (privacy and cost; SX-04) |
| US-39 | Notification Preferences and Email Digest | 3 | No SMTP in the MVP (SX-21) |
| US-43 | Ask the Baseline (Q&A with Citations) | 5 | Rev. 2 |
| US-44 | Requirements Health Analytics | 5 | Rev. 4 |
| US-46 | Search Across the Workspace | 3 | Rev. 3; map search and table filters cover the MVP |
| US-47 | Import Meeting Notes as Candidate Requirements | 5 | Could; not scheduled |
| US-48 | Link Requirements to Work Items | 3 | Rev. 5, to make room for US-60 and US-61 (SX-33) |
| US-54 | Structural Change Requests and Counter-Proposals | 5 | Could; not scheduled |

The post-semester roadmap for these is in `docs/planning/v5/IT314_RCD_Scope_Extension_v5.md` §12.

## 3. Functional Requirements Not Met on `main`

Computed with the same rule as document 01 §3: an FR is ✅ only when every story that traces to it or cites it is ✅ on `main`. The list below is every FR that is not ✅. Because every scheduled story is done, each FR here traces only to deferred stories, or to no story at all.

| **FR** | **Requirement (start of text)** | **Status** | **Stories** |
|---|---|---|---|
| FR-30 | The system shall allow users to generate and export flagged-issue, impact and consequence reports as PDF or CS… | ⏸ Deferred | US-16 (⏸) |
| FR-32 | The system shall generate an aggregated, executive-level summary report for periodic distribution to sponsors,… | ⏸ Deferred | US-17 (⏸) |
| FR-33 | The system shall allow the Client/Product Owner to configure the success metrics/KPIs to be tracked. Post-MVP;… | ⏸ Deferred | US-17 (⏸) |
| FR-34 | The system shall support configuration of an explicit "out of scope" list of requirement types or SRS sections… | — | No story card cites it (post-MVP or retired; see §8.2) |
| FR-35 | Merged into FR-36 (CR-14). | — | No story card cites it (post-MVP or retired; see §8.2) |
| FR-39 | The system shall provide read/write integration with common engineering tools (e.g., Jira, Confluence, GitHub)… | ⏸ Deferred | US-21 (⏸) |
| FR-40 | The system shall expose a documented, versioned REST API (JSON) for third-party developers, with configurable … | ⏸ Deferred | US-20 (⏸) |
| FR-41 | The system shall provide a mechanism to intake survey or customer-feedback data on how unclear requirements af… | ⏸ Deferred | US-23 (⏸) |
| FR-53 | Members shall be able to search messages, requirements and findings across the projects they can access, with … | ⏸ Deferred | US-46 (⏸) |
| FR-58 | When enabled for a project, the system may detect requirement-like statements in ordinary chat messages and su… | ⏸ Deferred | US-32 (⏸), US-47 (⏸) |
| FR-67 | Users shall be able to link a requirement to work items (an internal reference or an external URL) with an opt… | ⏸ Deferred | US-48 (⏸) |
| FR-71 | Members shall be able to set notification preferences per kind, and opt in to a daily or weekly email digest. … | ⏸ Deferred | US-39 (⏸) |
| FR-75 | Members shall be able to ask natural-language questions about a project's baseline; answers use only retrieved… | ⏸ Deferred | US-43 (⏸) |
| FR-76 | The system shall show project analytics computed from recorded data: requirement volatility (changes per requi… | ⏸ Deferred | US-44 (⏸) |
| FR-92 | Change requests may also split one requirement into several, merge several into one, or carry a reviewer's cou… | ⏸ Deferred | US-54 (⏸) |

## 4. Non-Functional Requirements and Measurements Not Met or Not Taken

### 4.1 Not met or not implemented

| **Item** | **NFR** | **Status** | **Evidence** |
|---|---|---|---|
| Upload rate limit | NFR-28, NFR-35 | **Not implemented.** Login (#125), sign-up, join codes, messages and authoring aids are limited; upload has only the 25 MB body-size guard | `project-status.md` §3; document 10 SEC-23 |
| Snapshot under concurrency | NFR-02 | At the snapshot: 50 maps opening at once p95 6.2–6.7 s (cp2). **After the snapshot** the cache of #138 brought this to **1.24 s**, but a reconnect storm (every map reloading every 30 s) is still **p95 5.59 s** against 2 s | `load/reports/cp2.md`; `evidence/load/load_test_summary.md`; document 10 §2.5 |
| Dashboard on a first visit | NFR-03 | **Not met with an empty cache:** live site, cold median 3.26 s, 1 of 6 under 3 s (warm: 6 of 6, median 0.48 s) | `evidence/nfr03_dashboard_timing.md`; document 10 §2.6 |
| HSTS | NFR-10 | **Not sent** by the live site, although the TLS scan grades it A+ | `evidence/tls_scan_summary.md`; document 10 SEC-26 |
| Confidence calibration | NFR-22 | **Not calibrated:** mean confidence 0.95 on right flags, 0.94 on wrong ones | `eval/reports/s6_live_classification.md`; document 10 §6.4 |
| Dependent findings | NFR-21 | **Weak:** held-out P / R / F1 0.43 / 0.75 / 0.55 in the final configuration (after the snapshot) | `eval/reports/accuracy_hybrid.md` §6 |
| Automated backup and restore | NFR-09 | **Not implemented** | docs/engineering/devops-guide.md |
| E-mail notifications | (US-39, deferred) | In-app notifications only. (Open sign-up with e-mail verification arrived after the snapshot, #147) | `project-status.md` §3 |
| File storage | — | Files are stored on the VM's local disk, not in object storage | `project-status.md` §3 |
| Fine-tuned embedding model (gap D6) | — | Not done | `project-status.md` §3 |
| Dependency audit as a gate | — | `pip-audit` runs in CI but only warns | `.github/workflows/backend-ci.yml`; document 10 SEC-19 |
| load/map_freshness.js | — | Fails on the current API until a one-line fix (the projects list is a page, not an array) | `evidence/load/load_test_summary.md` §3 |
| 100% statement and branch coverage | course requirement | **Not reached.** Snapshot: backend 93%, frontend 78.68% / 77.94%. After the snapshot: frontend 99.64% / 99.14% (`9018402`), backend 99% of statements (`6e73ffc`, CI, no branches) | document 06 §5, §6 |

### 4.2 Not measured

| **Measurement** | **NFR** | **Status** | **Evidence** |
|---|---|---|---|
| Analysis time of a 150–300 requirement SRS **with a model** | NFR-01 | Only rules-only on 60 requirements (16.6 s) | Not measured |
| Updated-SRS generation time **with a model** | NFR-38 | Only rules-only (1.01 s, no model calls) | Not measured |
| AI latency inside NFR-25 and NFR-26 | NFR-25, 26 | Measured rules-only | Not measured |
| Context pack on vs off | NFR-39 | Planned in `cp1.md`, never run live | Not measured |
| 30-suggestion correctness study and outcome distribution | NFR-36 | Needs human raters; `eval/suggestion_rating.py` ready | Not measured |
| Accuracy with Gemini (the primary provider) and with the production embedder (bge-small) | NFR-21, 05 | Every live run used Groq and `all-MiniLM-L6-v2` | Not measured |
| Backend branch coverage after #150; frontend coverage after `9018402` | course requirement | CI measures backend statements only and no frontend coverage | Not measured |
| Load from a remote client against the Azure VM | NFR-24–26, 32 | All k6 runs were local | Not measured |
| Manual WCAG 2.1 AA audit (contrast, 200% zoom, screen reader) | NFR-29 | Automated axe and keyboard checks pass; the manual audit was not done | Not measured |
| Per-story acceptance results on the live site (manual QA) | — | Checklists for US-01 and US-04 exist, not filled | document 08 §4.1 |
| Uptime over a long window | NFR-08 | 5 hours logged on 2 Dec (60 of 61 probes answered) | Not measured |
| Mutation testing: `permissions.py` in full; 8 unreached mutants; re-run after new tests; other modules | course requirement | Partial (28 of 215); not done | document 09 §7 |

**Measured after the previous version of this document** (and so removed from this list): live-model precision and recall (`accuracy_hybrid.md`), NFR-03, the TLS scan, the uptime log, the k6 re-run including `map_freshness.js`, and the production smoke test (9 of 9). Document 10 reports them.

## 5. Other Open Pull Requests

Every story PR is merged. Four PRs are still open (`evidence/pull_requests.md`, fetched 2 Dec 2026):

| **PR** | **Author** | **Title** | **Effect if merged** |
|---|---|---|---|
| #104 | Parth | Verify #94 Docker runtime fixes against current `main` | Runtime hardening for local Docker |
| #142 | Bansil | Project-only join codes and AI usage meter with log | Join codes per project; AI usage shown to managers |
| #115 | Keval | Comprehensive code review: security, architecture and quality audit | Documentation |
| #117 | Keval | `SECURITY.md`, `CONTRIBUTING.md`, config and LLM provider type fix, pipeline timing logs | Docs and hardening |

PR #123 (feedback loop, change summary, SRS section prompts) was closed without merging; the same work was merged as #128. PR #133, the combined coverage branch, was closed; its work reached `main` through #145 and #150 (document 06 §6).

## 6. Plan to Close

| **#** | **Action** | **Owner (from** `project-status.md` **§4)** |
|---|---|---|
| 1 | Rate-limit upload (per user and per address, like sign-up) | — |
| 2 | Snapshot under a reconnect storm: answer 304 to `?revision=` on top of the #138 cache; fix `load/map_freshness.js`; re-run the stress case | Dhvani, Affan |
| 3 | Improve Dependent and calibration; adjudicate the unlabelled findings (`accuracy_hybrid.md` §7); context-pack ablation; suggestion rating study; re-measure with Gemini and bge-small | Abhyudit, Keval, Madhav, Heet |
| 4 | Measure backend branch coverage and frontend coverage on `main`; cover the last 117 statements; write tests for the mutation survivors; re-run mutation testing | Affan, Abhyudit (coverage); Parth (mutation) |
| 5 | Backups (`pg_dump` schedule and a tested restore procedure) | Dhvani (DevOps) |
| 6 | Send HSTS; make `pip-audit` blocking; manual WCAG audit; long-window uptime monitor; cut the first-visit dashboard load (NFR-03) | Affan, Madhav |

## Appendix — Diagram Sources (Mermaid)

Each figure above is generated from the Mermaid source below. Paste a source into any Mermaid renderer (e.g. GitHub Markdown, mermaid.live, `mmdc`) to edit and re-render it.

#### Figure 1: Status of the 61 user stories on main @ 57d7906

```mermaid
pie showData
  title User stories by status (61)
  "Done on main" : 48
  "Deferred by plan" : 13
```
