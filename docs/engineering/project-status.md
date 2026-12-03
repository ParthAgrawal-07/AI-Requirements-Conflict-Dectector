# Project Status

**AI Requirements Conflict Detector — Live Dashboard**

| | |
|---|---|
| **Course** | IT314 — Software Engineering, Autumn 2026–27 |
| **Team size** | 10 members |
| **Plan** | Revision 5 — [`IT314_RCD_Sprint_Plan_v5.md`](../planning/v5/IT314_RCD_Sprint_Plan_v5.md) |
| **Current phase** | Complete. Sprint 7 (release) closed with the final submission on 3 Dec 2026; all Sprint 1–6 stories are merged. Submission documents: [`docs/final-submission/`](../final-submission/README.md) |
| **Last updated** | 3 Dec 2026 (against `main` at `782fad8`, PR #157, the last merge before the deadline) |

---

## 1. Status at a Glance

| Metric | Value | Note |
|---|---|---|
| Overall phase | Complete | Sprints 0–7 done; every scheduled story is on `main` |
| Delivered on `main` | 48 of 48 scheduled stories (224 points) | See [`feature-catalog.md`](feature-catalog.md) for each story's PRs |
| CI on `main` | Green | Every job of `Deploy (Azure VM)` passed on `782fad8` (run 46966726048, 2 Dec): lint and types, backend 4,790 tests, frontend 660 tests, E2E 31 passed / 3 skipped, pip-audit, Docker builds, deploy |
| Tests | Backend 99.34% statements, 98.27% branches · frontend 99.23% statements, 98.00% branches (local runs; CI: backend 99% statements) | Full results and evidence: [`docs/testing/`](../testing/README.md) |
| Deployment | Live on one Azure VM | Deployed by `.github/workflows/deploy-azure.yml` on every push to `main` ([`devops-guide.md`](devops-guide.md)) |
| Sprints | S0 (1 week) + S1–S6 (2 weeks each) + S7 release week | 14 weeks |
| Backlog stories | 61 (US-01–US-61) in 15 epics | US-23 is outcome-only, no development task |
| Story points | 284 total · **224 scheduled** · 60 deferred | 37 · 38 · 37 · 37 · 38 · 37 across S1–S6 |
| Priorities (points) | Must 168 · Should 74 · Could 42 | Must is 75% of scheduled points (decision D9) |
| Functional requirements | 107 (FR-01–FR-107) | Canonical numbering, `requirements-spec.md` |
| Non-functional requirements | 39 (NFR-01–NFR-39) | |
| Domain requirements | 25 (DR-01–DR-25) | |
| Stakeholder groups | 12 | 10 original + Workspace Owner / PM and Stakeholder Contributors (new in Step 7) |
| Checkpoints | CP1 end of Week 7 · CP2 end of Week 11 · Final demo Week 14 | |

## 2. Sprint Plan

| Sprint | Weeks | Goal | Points | Status |
|---|---|---|---|---|
| S0 | 1 | Re-baseline: tenancy and permission migration, spikes (WebSocket, map library), contracts, wireframes, benchmark plan | 0 (enablers) | ✅ Migrations, contracts, wireframes, benchmark plan, WebSocket and map spikes ([`docs/spikes/`](../spikes/)), Playwright skeleton |
| S1 | 2–3 | Join by code, roles, workspaces and projects **with compulsory context**, upload and extract an SRS | 37 | ✅ All 9 stories merged (#7, #8, #26, #27, #37–#40, #43, #45) |
| S2 | 4–5 | Detection engine, real-time channels, custom roles | 38 | ✅ All 7 stories merged (#42, #46, #47, #50–#52, #56–#59); usability sessions in [`docs/usability/`](../usability/) |
| S3 | 6–7 | Composer, live analysis, **live map**, review → **CP1** | 37 | ✅ All 7 stories merged (#60–#70, CP1 benchmark #93) |
| S4 | 8–9 | Issues (AI and human-raised), PR-style change requests, findings delta, agreement rules, versions | 37 | ✅ All 7 stories merged (#71–#88) |
| S5 | 10–11 | AI suggestions with feedback, decision rules, rule-based cross-checks, notifications, dashboard, baselines, lint and pre-flight → **CP2** | 38 | ✅ All 8 stories merged (#87–#103); CP2 report `eval/reports/cp2.md`, load test `load/reports/cp2.md` |
| S6 | 12–13 | Written change log, map preview and time slider, **LLM-generated updated SRS**, export + open-items report, compliance, severity, votes | 37 | ✅ All 10 stories merged (#106–#111, #113, #114, #116, #118, #122, #128, #129); final accuracy report `eval/reports/final.md` (#105) |
| S7 | 14 | Release: bug bash, deployment freeze, demo data, rehearsal, final report | 0 | ✅ Final push merged 30 Nov – 2 Dec (#131–#157, see [`history.md`](history.md#sprint-7--release-and-final-push-30-nov--2-dec-2026)); final submission 3 Dec |

## 3. What Is Not Complete

Every story scheduled in Sprints 1–6 is merged to `main`. What was not built, or not measured:

**Deferred by plan** (not built, 60 points): US-16 issue/impact report export, US-17 executive/ROI report,
US-20 documented third-party API, US-21 Jira/Confluence/GitHub integration, US-23 end-customer feedback
(outcome only), US-32 requirements suggested from chat, US-39 notification preferences and e-mail digest,
US-43 Q&A over the baseline, US-44 health analytics, US-46 workspace search, US-47 meeting-notes import,
US-48 links to work items, US-54 structural change requests. Reasons in
[`feature-catalog.md` §3](feature-catalog.md#3-deferred--post-mvp-backlog).

**Measured after Sprint 6** (detail in [`docs/testing/README.md`](../testing/README.md)):

* Live-model classification ([`eval/reports/accuracy_hybrid.md`](../../eval/reports/accuracy_hybrid.md) §6,
  Groq `openai/gpt-oss-120b`, hybrid candidates, benchmark v2): 73 of 82 labelled issues found (recall
  **0.89**), strict precision **0.75**; recall 1.00 for Conflicting, Ambiguous and Incomplete. **Dependent is
  weak**: held-out precision / recall / F1 0.43 / 0.75 / 0.55. The labelled set is small.
* Rules and other checks, unchanged since the final accuracy report ([`eval/reports/final.md`](../../eval/reports/final.md)):
  extraction 60/60; rule checks catch 16/16 rule-labelled reworded conflicts with 0/5 false positives, 4/5
  held-out, and 5 of 8 planted conflicts with 0 hits on 1,770 non-conflicting pairs (NFR-37); SRS fidelity and
  change-log checks pass.
* Mutation testing: backend (mutmut) 73.9% over 10 modules; frontend (Stryker) 79.67% over 9 files.
* Load (k6, rules-only, local stack): NFR-24, NFR-25, NFR-26 and NFR-32 pass; the map snapshot under a
  reconnect storm does not (p95 5.59 s against NFR-02's 2 s).
* Live site: production smoke test 9/9; TLS grade A+ (HSTS not sent at the time of the scan); NFR-03 dashboard
  warm median 475 ms, cold median 3.26 s (1 of 6 cold loads under 3 s).

**Not measured or not done:**

* The 30-suggestion correctness study (NFR-36) needs human raters; it has no results.
* A manual WCAG 2.1 AA audit (only the automated axe checks run), per-story acceptance on the live site, and
  usability-session numbers for US-22.
* NFR-01 and NFR-38 were timed without a model and on 60 requirements, so they are not the NFRs as written.
* Backups (NFR-09) are not implemented.
* Advanced ML depth (a fine-tuned embedding model, gap D6) was not done; an NLI cross-encoder that orders the pairs to
  classify (ADR-38) was merged after the deadline (#160, 3 Dec) and is off unless `NLI_MODEL` is set.

**Known limits:** upload is not rate-limited (login, sign-up, join codes, messages and authoring aids are);
notifications are in-app only (e-mail digests are US-39, deferred); the only mail sent is the open sign-up
verification link (ADR-37, needs `SMTP_HOST`); files are stored on the VM's local disk.

## 4. Team and Areas of Ownership

From Sprint 3 the work is divided **by feature, not by layer**: each owner builds a feature's backend, UI and
tests, testers also own features, and code lines across Sprints 2–6 are balanced to within about ±5% per
person. Full rules, line counts and roles: [Sprint Plan §2](../planning/v5/IT314_RCD_Sprint_Plan_v5.md#2-team-and-areas-of-ownership).

| Member | Role from Sprint 3 | Features they own (backend + UI + tests) |
|---|---|---|
| **Parth** | Backend lead, integration lead; reviews every migration and permission change | US-37 lifecycle · US-35 merge and agreement guard · US-57 decision rules engine |
| **Dhavni didi** | Real-time, map backend, DevOps | US-14 deltas and narrator · US-52 auto issues · US-38 bell and inbox UI · US-50 preview layer and history · US-18 compliance UI · S5 load test |
| **Bansil** | Authoring and the updated SRS | US-36 ownership · US-33 change editor · US-51 authoring panel · US-61 SRS generation and fidelity · US-41 exporters |
| **Pranshu** | Composer, change requests, baselines, SRS API; app shell | US-30 composer · US-33 change-request page · US-40 baselines · US-51 authoring-aids API · US-61 SRS API · US-41 export API · US-15 AI feedback API |
| **Heet** | Retrieval, impact, reviews, change log | US-31 retrieval · US-11 impact · US-35 reviews · US-58 rule checks · US-06 thresholds · US-55 change log · US-50 time slider |
| **Keval** | LLM and AI quality; reviews every LLM call | US-31 classification · US-34 narrative · US-51 lint engine and pre-flight · US-58 extraction · US-15 feedback loop and view · US-61 prompts and SRS screen |
| **Madhav** | Clarification and consequences | US-09 clarification · US-34 consequence checks · US-45 suggestion service · S6 security tests |
| **Abhijeet** | Map UI, issues, notifications and compliance backends, changes API | US-14 map UI · US-52 issue pages · US-38 notifications backend · US-18 compliance backend · US-55 changes API |
| **Abhyudit** | Testing (accuracy) + features | US-31 requirement runs · US-56 concerns · US-13 dashboard · US-45 suggestion panel · US-42 timeline · US-59 open items · US-08 severity |
| **Affan** | Testing (E2E, security) + features | US-10 finding review · US-12 version history · US-35 merge box · US-57 decision owners · US-53 discussion and votes |

Scrum Master rotates: Parth (S0–S1), Dhavni didi (S2), Bansil (S3), Pranshu (S4), Heet (S5), Keval (S6), Madhav (S7). The team names one fixed Product Owner proxy for the semester.

## 5. Risks Being Watched

| Risk | Mitigation | Owner |
|---|---|---|
| Sprint loads of 37–38 points are above revision 1 (D12) | Recalibrate after Sprint 1 with actual velocity; midpoint rule and cut order from Sprint 2 | Scrum Master |
| US-05 (13 pts) is the riskiest story | Tasks 5a/5b/5c with milestones; if 5a is not done by day 5, US-07, US-49, US-22 move to Sprint 3 | Keval, Heet |
| Real-time layer and map performance (D10, D14) | Sprint 0 spikes; polling fallback (map refresh every 5 s); cluster view, table view, 2-hop focus | Dhavni didi, Abhijeet |
| Conflicts missed because wording differs | Rule-based cross-checks (US-58); recall measured below the similarity threshold (NFR-37); human-raised concerns (US-56) | Heet, Keval, Abhyudit |
| LLM spend above 80% of the course budget | Shorten the context pack, lower top-*k*, raise thresholds, limit pre-flight, rely on the cache | Keval |
| Two frontend developers for many screens (D13) | Component kit from Sprint 0; Bansil and Madhav wire some UI in Sprints 5–6 | Pranshu |
| Generated SRS misstates the baseline (D20) | Requirement text inserted by the system, never the LLM; fidelity check blocks publishing (DR-25) | Bansil, Abhyudit |

Full risk list: [`IT314_RCD_Scope_Extension_v5.md` §10](../planning/v5/IT314_RCD_Scope_Extension_v5.md#10-risks-introduced-by-the-widening); open decisions: [`IT314_RCD_Epics_v5.md` §6](../planning/v5/IT314_RCD_Epics_v5.md#6-gaps-and-decisions).

## 6. Document Index

See `INDEX.md` for the master index and change-impact matrix. This dashboard is a summary view; it does not duplicate detail owned by the other documents.
