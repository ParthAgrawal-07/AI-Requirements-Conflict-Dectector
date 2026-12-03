> Converted from the final-submission document `5_08_GUI_Testing.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**GUI Testing**

Component tests (Vitest + React Testing Library), end-to-end browser tests (Playwright), GUI test cases, manual checklists and usability sessions

| **Field** | **Value** |
|---|---|
| Document | 08 — GUI Testing |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | frontend/tests (28 files, 209 tests), e2e/*.spec.ts, docs/qa, docs/usability, evidence/frontend_test_coverage.txt on main @ 57d7906 (29 Nov 2026) |

## 1. Approach

The GUI is tested at three levels:

| **Level** | **Tool** | **What it proves** | **Size on** `main` |
|---|---|---|---|
| Component / page | Vitest + React Testing Library + jsdom; `fetch` and the WebSocket mocked; `renderWithProviders` from `tests/test-utils.tsx` | Each page renders the right data, hides actions the user lacks permission for, validates input, handles empty, loading and error states, and is usable with the keyboard | 28 files, **209 tests, all passing** |
| End-to-end | Playwright (`e2e/`) against the full Docker Compose stack in a real Chromium browser | The protected demo paths work across browser, API, worker, database and WebSocket | 6 specs, 33 tests (14 of them one axe scan per screen); **E2E workflow green on main** (#130, 29 Nov 2026) |
| Manual | Per-story QA checklists (`docs/qa/`) and US-22 usability sessions (`docs/usability/s2-sessions.md`) | Look and feel, wording, flows a script does not cover | Checklists for US-01 and US-04; session plan |

Tests query the page **by role, label and text** (`getByRole`, `getByLabelText`), as a user or a screen reader would, not by CSS class. This makes the GUI tests accessibility checks as well.

## 2. GUI Test Cases (automated)

Status **Pass** = the test passed in the Vitest run on `main` at `57d7906` (30 Nov 2026: 209 passed, `evidence/frontend_test_coverage.txt`). Test paths are in `frontend/tests/`; `›` separates the file, the `describe` group and the test name.

### 2.1 Sign-in, sign-up and session

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-01 | US-19 | Login page open | Enter e-mail and password, press **Sign in** | Valid credentials | Signed in; token kept in memory only (not in storage) | frontend/tests/auth.test.tsx › LoginPage › signs in with the OAuth2 form and keeps the token in memory only | Pass |
| GT-02 | US-19 | Login page | Submit wrong credentials | Wrong password | The server's generic message is shown | auth.test.tsx › shows the server's generic message on bad credentials | Pass |
| GT-03 | US-25 | Join link `/join/ABCD-EFGH` | Open the link while signed out | Link with a code | Sign-up page opens with the code pre-filled | auth.test.tsx › prefills the code from a join link; members.test.tsx › sends a signed-out visitor with a link to sign-up with the code filled in | Pass |
| GT-04 | US-19 | Sign-up page | Submit with a bad code | Invalid code | The single refusal message | auth.test.tsx › shows the one refusal message for a bad code | Pass |
| GT-05 | US-27 | Code needs approval | Sign up | Approval code | Explains the pending approval instead of opening a workspace | auth.test.tsx › explains a pending approval instead of opening a workspace | Pass |
| GT-06 | US-19 | Signed in, page reloaded | Reload the browser | — | Page reopens from the refresh cookie without signing in again | auth.test.tsx › reopens the page after a reload from the refresh cookie, without signing in | Pass |
| GT-07 | US-19 | Signed in | Click **Sign out** | — | Session revoked on the server; sign-in page shown | auth.test.tsx › revokes the session on the server when signing out | Pass |
| GT-08 | US-24 | Platform admin with no workspace | Open `/` | — | Taken straight to Create the first workspace; others see how to join | root-redirect.test.tsx › takes a platform admin straight to creating the first workspace; shows anyone else how to join | Pass |

### 2.2 Members, roles, join codes and project setup

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-09 | US-25 | Join codes tab, manager | Open the role list for a new code | — | Owner and Admin are never offered | members.test.tsx › JoinCodesTab › never offers Owner or Admin | Pass |
| GT-10 | US-25 | Manager | Create a code with 7 days and approval | Expiry 7 days | Code shown once with chosen expiry and approval; listed later by hint with uses; can be revoked | members.test.tsx › creates a code and shows it once…; lists codes by hint with uses, and revokes | Pass |
| GT-11 | US-26 | Members tab, manager | Change a role inline; remove a member; leave | — | Role changed; member removed; leave works | members-roles.test.tsx › lets a manager change a role inline, remove others, and leave as themself | Pass |
| GT-12 | US-49 | Roles tab | Create a custom role from the permission checklist | Selected permissions | Role created; default roles read-only | members-roles.test.tsx › creates a custom role from the permission checklist; keeps default roles read-only… | Pass |
| GT-13 | US-60 | Project in setup | Open the project | — | Setup banner lists the missing fields; wizard round-trips the brief sending only changed fields | members.test.tsx › Setup wizard › shows the Setup banner with the missing fields; round-trips the brief… | Pass |

### 2.3 Upload and requirements

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-14 | US-01 | Member with/without `baseline.manage` | Open the upload dialog | — | Baseline option shown only with `baseline.manage` | upload.test.tsx › renders upload form and shows baseline option only…; hides baseline option… | Pass |
| GT-15 | US-01 | Upload dialog | Press Upload with no file | No file | Validation message; nothing sent | upload.test.tsx › validates that a file must be selected before submit | Pass |
| GT-16 | US-04 | Upload running / failed | Watch the document list | — | Status, progress bar while processing, error for failed documents | upload.test.tsx › renders status, progress bar for processing, and error for failed docs | Pass |
| GT-17 | US-02 | Extracted requirements | Open the requirements table | — | Printed ID, text, state with version, owner, origin, group; uncertain items flagged | requirements.test.tsx › shows printed ID, text, state…; flags items extraction was unsure about | Pass |
| GT-18 | US-01 | Viewer | Open the requirements page | — | No Upload SRS button | requirements.test.tsx › hides Upload SRS from a viewer | Pass |

### 2.4 Composer, channels and live result card

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-19 | US-30 | Composer, template chosen | Leave a slot empty | Empty slot | Cannot propose; missing slots named | composer.test.tsx › cannot propose until every slot is filled | Pass |
| GT-20 | US-30 | Composer | Type for 5 s | — | Private draft saved every 5 s while there are changes, one save at a time | composer.test.tsx › saves a private draft every 5 seconds… | Pass |
| GT-21 | US-51 | Composer | Type "fast, user-friendly" | Vague words | Quality meter and hints; underlined runs; never blocks | authoring.test.tsx › shows the quality meter and the hints, and never blocks | Pass |
| GT-22 | US-51 | Composer | Run pre-flight | — | Dry run draws the ghost node on the map preview | authoring.test.tsx › runs a pre-flight dry run and draws the ghost node | Pass |
| GT-23 | US-29 | Channel open | Type a message and press Enter; pick a mention with the keyboard | Keyboard only | Message sent and shown; mention token sent | channels.test.tsx › sends with the keyboard alone…; picks a mention from the list with the keyboard… | Pass |
| GT-24 | US-29 | Archived channel / viewer | Open the channel | — | Read-only composer | channels.test.tsx › is read-only when archived and for members who cannot post | Pass |
| GT-25 | US-31 | Clean analysis result | Open the result card | — | Says a clean result can miss conflicts, never that it is verified; offers Raise a concern | result-card.test.tsx › says a clean result can miss conflicts…; lets a member raise a concern… | Pass |
| GT-26 | US-31 | Budget exhausted | Open the card | — | Says it is waiting for budget | result-card.test.tsx › says it is waiting for budget | Pass |

### 2.5 Findings, review, issues and suggestions

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-27 | US-07 | Findings exist | Open the findings page and a finding | — | Category, confidence, low-confidence marker; side-by-side view with the clause highlighted | findings.test.tsx › shows category, confidence…; opens a finding side by side… | Pass |
| GT-28 | US-10 | Finding drawer | Click Dismiss | — | Asks why before dismissing | review.test.tsx › asks why before dismissing | Pass |
| GT-29 | US-10 | Protected finding, analyst | Open the drawer | — | Says it is for compliance reviewers; no action buttons | review.test.tsx › says a protected finding is for compliance reviewers instead of offering buttons | Pass |
| GT-30 | US-56 | Issue list | Filter by assigned to me | — | Filtered on the server | issues.test.tsx › filters on the server by status and by 'assigned to me' | Pass |
| GT-31 | US-52 | Concern dialog | Choose Conflict and one requirement | One requirement | Asks for two requirements for a conflict | issues.test.tsx › asks for two requirements for a conflict and posts the concern | Pass |
| GT-32 | US-45 | Suggestion panel | Open; accept an option | — | Three labelled options with trade-offs and both owners' preference; accepting opens the change editor pre-filled, linked to the issue | suggestions.test.tsx › shows three labelled options…; accepting opens the change editor pre-filled… | Pass |
| GT-33 | US-38 | Notification event arrives | Look at the bell | — | Unread count updates; inbox grouped by reason | suggestions.test.tsx › shows the unread count on the bell; a notification event refreshes the inbox and the bell | Pass |

### 2.6 Change requests, map, dashboard and discussion

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-34 | US-33 | Approved requirement | Edit the text in the change editor | New text | Current text pre-filled, edit diffed, pre-flight shown | change-requests.test.tsx › pre-fills the current text, diffs the edit and shows the pre-flight | Pass |
| GT-35 | US-35 | Open request | Look at the merge box | Unmet conditions | Every condition with ✓ or ✗; merge disabled until all pass | change-requests.test.tsx › lists every condition with ✓ or ✗ and keeps merge disabled until all pass | Pass |
| GT-36 | US-35 | Member without `rcr.merge` | Look at the merge box | — | Merge greyed out with the reason | change-requests.test.tsx › greys merge out with the reason for a member without rcr.merge | Pass |
| GT-37 | US-34 | Checks report | Open the Checks tab | — | Findings delta first, then each check with an icon and a word, risk and AI summary | change-requests.test.tsx › puts the findings delta first… | Pass |
| GT-38 | US-14 | Map open | A delta arrives / a gap occurs | — | New node and edge added and described in the feed; gap triggers a snapshot re-fetch | map.test.tsx › adds the new node and edge…; re-fetches the snapshot when a delta does not follow… | Pass |
| GT-39 | US-14 | Map | Switch to the table view | — | The same data shown as tables | map.test.tsx › shows the same data as tables | Pass |
| GT-40 | US-13 | Dashboard | Click a count | — | Every number opens its filtered list | insights.test.tsx › shows the counts and every number opens its filtered list | Pass |
| GT-41 | US-40 | Two baselines | Compare v1.1 with v1.0 | — | Added, changed with diff, removed | insights.test.tsx › compares v1.1 with v1.0… | Pass |
| GT-42 | US-53 | Discussion panel | Vote with a reason; toggle Watch | — | Vote recorded; pressed state announced | discussion.test.tsx › lets a stakeholder vote with a reason and comment; toggles watching and announces the pressed state | Pass |

### 2.7 Sprint 6: updated SRS, severity, compliance, change log and time slider

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-46 | US-61 | Project with open findings on the baseline | Open the Updated SRS page | — | The readiness checklist links to what blocks it; **Generate** stays disabled | srs.test.tsx › SrsPage › shows the readiness checklist with links to what blocks it, and generation stays disabled | Pass |
| GT-47 | US-61, DR-25 | A generated draft | Review the sections; try to publish | — | AI sections are labelled, requirement sections locked; publish waits for a passing fidelity check | srs.test.tsx › SrsPage › reviews a draft: AI sections are labelled, requirement sections locked, publish waits for fidelity | Pass |
| GT-48 | US-41, US-59 | Published versions | Open the version list and the baseline list | — | Versions listed with DOCX, PDF and Markdown exports and a note on what the export leaves out; each baseline links to the updated SRS and its exports | srs.test.tsx › lists published versions with exports and says what the export leaves out; BaselineList exports › links to the updated SRS and exports each baseline | Pass |
| GT-49 | US-08, NFR-29 | Finding with a severity | Look at the finding card | — | Severity shown as a shape **and** a word beside confidence; the protected flag shown; "no severity" stated when unset | compliance.test.tsx › FindingCard severity and protection › shows severity as a shape and a word beside confidence, and the protected flag; says when no severity is set | Pass |
| GT-50 | US-08 | Reviewer on a finding | Choose a new level and give a reason | Level + reason | The system's proposal stays visible after the override; a protected finding's severity is kept for compliance reviewers | compliance.test.tsx › SeverityControl › shows the system's proposal after an override and saves a new level with a reason; keeps a protected finding's severity for compliance reviewers | Pass |
| GT-51 | US-18 | Compliance Reviewer; protected requirement | Remove protection | — | A reason is asked for first; the control is not offered without `req.protect` | compliance.test.tsx › ProtectionControl › asks for a reason before removing protection; is not offered without req.protect | Pass |
| GT-52 | US-18, NFR-30 | Compliance queue | Open the queue; Tab through the rows; export the trail | Keyboard | Lists what waits for sign-off per protected requirement; every row link focusable in order; members without the permission get an explanation and no data is loaded | compliance.test.tsx › ComplianceQueue › lists what waits for compliance…; explains itself to members who have no compliance permission…; is reachable by keyboard… | Pass |
| GT-53 | US-15 | PM on the AI feedback page | Read the report; change the threshold | New threshold | Dismissal reasons per category and pattern, surfaced patterns, suggestion outcomes; acceptance rate from decided suggestions only; threshold saved | compliance.test.tsx › AiFeedbackPage › shows dismissal reasons per category and pattern…; lets a project manager change the threshold; computes the acceptance rate from decided suggestions only | Pass |
| GT-54 | US-55 | Changes panel open | Choose a change; filter by person, kind and revision; read the summary | Filters | Each change shown as a sentence and its elements highlighted on the map; exact counts; the AI paragraph labelled | change-log.test.tsx › ChangesPanel › lists every change as a sentence…; filters by person, kind and the time slider's revision; summarises with exact counts and keeps the AI paragraph labelled | Pass |
| GT-55 | US-50, US-42 | Map with history; requirement detail | Move the time slider; open the timeline; preview a change request | Keyboard (range input) | Native range input moves through revisions and marks the past read-only; timeline newest first with links; preview fades resolved items and highlights new findings; pre-flight drafts drawn as ghost nodes | change-log.test.tsx › TimeSlider › is a native range input…; Timeline › lists a requirement's activity newest first…; preview overlays › fades what a change request resolves…; draws a pre-flight draft as a ghost node… | Pass |

### 2.8 Keyboard and accessibility behaviour of shared components (NFR-29, NFR-30)

| **ID** | **Story** | **Preconditions** | **Steps** | **Input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|---|
| GT-43 | NFR-30 | Drawer open | Press Escape; Tab through | Keyboard | Drawer closes on Escape; focus trapped between first and last focusable elements | components.test.tsx › calls onClose when Escape key is pressed; traps focus… | Pass |
| GT-44 | NFR-30 | Tabs | Use arrow keys | Keyboard | Tabs switch with the keyboard | components.test.tsx › renders tablist and switches tabs via keyboard navigation; requirements.test.tsx › moves between tabs with the arrow keys | Pass |
| GT-45 | NFR-29 | Checks tab / merge box | Read statuses | — | Every status has an icon and a word, not colour alone | change-requests.test.tsx › puts the findings delta first, then each check with an icon and a word… | Pass |

## 3. End-to-End GUI Tests (Playwright)

| **ID** | **Story** | **Spec** | **Test** | **Key assertions** | **Status** |
|---|---|---|---|---|---|
| E2E-01 | NFR-23 | e2e/smoke.spec.ts | the API is healthy | `GET /health` OK | Pass |
| E2E-02 | NFR-23 | e2e/smoke.spec.ts | the API is ready: database and Redis answer | `GET /health/ready` → `{status: ready, checks: {database: ok, redis: ok}}` | Pass |
| E2E-03 | US-19 | e2e/smoke.spec.ts | a signed-out visitor is sent to sign in | URL `/login`, heading Welcome back | Pass |
| E2E-04 | — | e2e/smoke.spec.ts | a deep link survives a reload: the server falls back to the app | 200, then redirected to `/login` | Pass |
| E2E-05 | — | e2e/smoke.spec.ts | the component kit renders | Heading Component kit, tab Join codes visible | Pass |
| E2E-06 | NFR-11 | e2e/smoke.spec.ts | the API refuses without a token, in the standard error shape, and leaks nothing | 401; `nosniff`; 32-hex request id; body has only `error`; no stack trace | Pass |
| E2E-07 | US-19 | e2e/smoke.spec.ts | a wrong password is refused without saying which part was wrong | Known and unknown e-mail both 401 with the same message | Pass |
| E2E-08 | NFR-10 | e2e/smoke.spec.ts | production hides the API docs and schema | `/docs` and `/openapi.json` 404 when `E2E_PRODUCTION=1` | Pass on production (2 Dec 2026); skipped in CI by design |
| E2E-09 | US-19 | e2e/smoke.spec.ts | a member signs in and reaches their workspace | Main navigation and Sign out visible | Pass |
| E2E-10 | US-19, US-25, US-01, US-02 | e2e/join_upload.spec.ts | create code → join → upload → see requirements | Code format `XXXX-XXXX`; developer lands on project; no Baseline option; `REQ-014` visible; code shows `1 /` uses | Pass |
| E2E-11 | US-19 | e2e/join_upload.spec.ts | a used-up or wrong code is refused with one generic message | Alert "We could not create an account" | Pass |
| E2E-12 | US-25, US-30, US-31, US-14 (CP1) | e2e/cp1_collab.spec.ts | CP1: join → compose → result card → every open map updates | A new developer joins by code, composes a requirement, sees its result card, and the manager's open map table shows it live | Pass |
| E2E-13 | US-33, US-35 | e2e/change_request.spec.ts | change request: no self-approval, merge permission, edits dismiss approvals, needs update | Author cannot approve; merge needs `rcr.merge`; an edit dismisses earlier approvals; needs update shown | Pass |
| E2E-14 | CP2 loop | e2e/cp2_full_loop.spec.ts | CP2: rule conflict → issue for both owners → AI suggestions → edited and accepted → decided → merged → v1.1 vs v1.0 | Issue assigned to both owners; 3 options; preference marks; pre-filled change; findings delta; merge enabled; "Merged: … is now v2."; comparison line | Pass |
| E2E-15 | NFR-29, NFR-30 | e2e/a11y.spec.ts | sign-in, sign-up and join pages pass axe | No WCAG 2.0/2.1 A or AA violation (axe-core) | Pass |
| E2E-16 | NFR-30 | e2e/a11y.spec.ts | signing in works from the keyboard alone | Sign-in completed without a mouse | Pass |
| E2E-17 | NFR-29 | e2e/a11y.spec.ts | <screen> passes axe, for 14 screens: Project home, Map, Requirements, Composer, Findings, Issues, Change requests, Change editor, Baselines, Updated SRS, Insights, AI feedback, Compliance, Project settings | No WCAG 2.0/2.1 A or AA violation on any of the 14 screens; the accepted-violations list is empty | Pass |
| E2E-18 | NFR-29 | e2e/a11y.spec.ts | the inbox and members pages pass axe | No violation | Pass |
| E2E-19 | NFR-30, US-14 | e2e/a11y.spec.ts | the map's table view and requirement drawer work from the keyboard | Drawer opens and closes from the keyboard | Pass |
| E2E-20 | NFR-30, US-50 | e2e/a11y.spec.ts | the time slider moves with the arrow keys | Revision changes with the arrow keys | Pass |

The E2E workflow (`.github/workflows/e2e.yml`) starts the stack, seeds the demo workspace (`python -m app.cli seed-demo`) and runs `npx playwright test`. Since #127 it sets `VITE_REALTIME_ENABLED=true`, because the CP1 and change-request specs wait for live WebSocket events. Its runs on `main` for #127, #130 and the 29 Nov evaluation commit all succeeded (`evidence/ci_runs_main.txt`). The CP1 and change-request specs came with PR #127, and the accessibility spec and production smoke tests with PR #130. Tenant isolation is tested at the API level (`backend/tests/security/test_isolation.py`, `tests/realtime/test_cp1_isolation.py`), not in Playwright.

## 4. Manual GUI Checks

### 4.1 Per-story QA checklist

`docs/qa/QA_Checklist_Template.md` defines the manual checks for every story:

- **Acceptance-criteria trace:** each criterion has an automated test or a written manual step.
- **Functional:** happy path, empty, loading and error states, invalid input, double submit, refresh and back button.
- **Domain rules:** requirement text never silently changed, AI content visibly labelled, compliance items routed to manual review, category plus confidence plus rationale shown.

Story checklists exist for US-01 and US-04 (`docs/qa/stories/`).

### 4.2 Usability sessions (US-22, NFR-31)

`docs/usability/s2-sessions.md` plans five sessions with users from outside the team on the low-fidelity prototypes (`/prototypes`). The tasks are: write a test case from a finding; find a channel and post a requirement in under 5 minutes; find who must agree to a change.

## 5. Coverage of the GUI Code

From the Vitest v8 report (document 06 §5.4): **78.68% statements, 77.94% branches** at the snapshot.

**After the snapshot** (document 06 §6.1): Affan's frontend coverage tests (#145, 2 Dec) raised this to **99.64% statements and 99.14% branches** with 622 tests on `9018402`. On `6e73ffc` CI ran **660 frontend tests in 61 files** (no coverage collected) and **Playwright 31 passed, 3 skipped** (`evidence/ci_test_results_main_6e73ffc.txt`). The best-covered areas are `features/notifications` (100% statements), `features/feedback` (99.0%), `features/auth` (98.5%), `components` (97.8%), `features/baselines` (97.8%), `features/issues` (96.8%) and `features/requirements` (96.4%). The Sprint 6 screens reach 84.7% (`features/srs`) and 92.8% (`features/compliance`). The weakest are `features/map` (63.2%; the Cytoscape canvas cannot be laid out in jsdom and is covered by E2E), `features/setup` (31.6%), `features/projects` (51.0%) and the developer-only pages (`kit` 3.8%, `prototypes` 22.0%).

## 6. Results Summary

| **Set** | **Cases** | **Pass** | **Fail** | **Not run** |
|---|---|---|---|---|
| GUI component cases (GT) | 55 | 55 | 0 | 0 |
| End-to-end (E2E) | 20 | 20 | 0 | 0 |

E2E-08 is skipped in CI on purpose: it checks what production must hide, so it runs only against the deployed site.

**Production smoke run, 2 Dec 2026, 09:04 UTC** (`evidence/production_smoke_test.txt`). Against https://rcd-demo.indiasouthcentral.cloudapp.azure.com/, which was then running `main` at `9018402` (the API on the same host: Caddy routes `/api/*`, `/ws` and `/health` to the backend), with `e2e/smoke.spec.ts` from the `57d7906` tree, Playwright 1.48.2, Chromium, one worker. Command, in `e2e/`: `E2E_PRODUCTION=1 E2E_BASE_URL=<site> E2E_API_URL=<site> E2E_SMOKE_EMAIL=<account> E2E_SMOKE_PASSWORD=<…> npm run test:smoke`. **9 passed in 26.9 s.**

| **#** | **Test (**`smoke.spec.ts`**)** | **Case** | **Result** | **Time** |
|---|---|---|---|---|
| 1 | the API is healthy | E2E-01 | Pass | 584 ms |
| 2 | the API is ready: database and Redis answer | E2E-02 | Pass | 252 ms |
| 3 | a signed-out visitor is sent to sign in | E2E-03 | Pass | 6.5 s |
| 4 | a deep link survives a reload: the server falls back to the app | E2E-04 | Pass | 4.3 s |
| 5 | the component kit renders | E2E-05 | Pass | 3.4 s |
| 6 | the API refuses without a token, in the standard error shape, and leaks nothing | E2E-06 | Pass | 121 ms |
| 7 | a wrong password is refused without saying which part was wrong | E2E-07 | Pass | 572 ms |
| 8 | production hides the API docs and schema | E2E-08 | Pass | 197 ms |
| 9 | a member signs in and reaches their workspace | E2E-09 | Pass | 5.5 s |

## Appendix — Frontend Test Inventory

| **File** | **Tests** | **Test names** |
|---|---|---|
| tests/App.test.tsx | 1 | passes until real component tests are written |
| tests/api-client.test.ts | 13 | sends the in-memory token and parses JSON; turns the backend error body into an ApiError with code and field errors; keeps details that are not field errors, such as a blocked merge's unmet conditions; resolves a queued action's empty 202 to undefined; calls the unauthorized handler when a signed-in request gets 401; reports a network failure as a readable error; drops empty query values; refreshes an expired token once and retries the request with the new one; ends the session when the refresh cookie is gone too; shares one refresh between concurrent callers; answers null instead of throwing when the server is unreachable; does not try to refresh a failed sign-in; sends credentials only to the cookie routes |
| tests/auth.test.tsx | 9 | signs in with the OAuth2 form and keeps the token in memory only; shows the server's generic message on bad credentials; prefills the code from a join link; creates the account and opens the joined workspace; explains a pending approval instead of opening a workspace; shows the one refusal message for a bad code; reopens the page after a reload from the refresh cookie, without signing in; sends a visitor without a session to sign in; revokes the session on the server when signing out |
| tests/authoring.test.tsx | 7 | finds the same issues as the server, in reading order, with offsets; uses the server's weights and bands; cuts the text into underlined runs; shows the quality meter and the hints, and never blocks; runs a pre-flight dry run and draws the ghost node; says when the budget is spent; shows the AI wording as a diff and applies it only on Accept |
| tests/change-log.test.tsx | 8 | lists every change as a sentence and highlights its elements when chosen; filters by person, kind and the time slider's revision; summarises with exact counts and keeps the AI paragraph labelled; lists a requirement's activity newest first, each linking to its detail; is a native range input that moves through the revisions and marks the past read-only; explains itself until there is a past to show; fades what a change request resolves and makes its new findings glow; draws a pre-flight draft as a ghost node with edges only for relations it can name |
| tests/change-requests.test.tsx | 17 | pre-fills the current text, diffs the edit and shows the pre-flight; opens the request against the version it read, with the issues it resolves; tells a member without rcr.open that they cannot propose; shows the header, the reviewers and dismissed approvals struck through; sends a review with an inline comment picked in Files changed; shows 'needs update' with a three-way view, and the proposer can update the request; lists every condition with ✓ or ✗ and keeps merge disabled until all pass; accepts an open High finding as a risk with a reason; lists the unmet conditions from a 409 merge_blocked; greys merge out with the reason for a member without rcr.merge; says what a merged request became; puts the findings delta first, then each check with an icon and a word, risk and the AI summary; says when the results are stale and re-runs them; waits honestly while no report exists; shows a deprecation as the whole text removed; quotes inline comments on the current revision only; refresh the request and, on a merge, the requirement, its versions and the issues |
| tests/channels.test.tsx | 9 | turns picked names into tokens and tokens back into names, as text; lists channels with unread counts and offers + Channel only to managers; renders bodies as text, mentions as names, and marks former members and edits; sends with the keyboard alone and shows the new message; picks a mention from the list with the keyboard and sends its token; is read-only when archived and for members who cannot post; opens a thread in the drawer with its replies and a reply box; offers Edit and Delete on your own chat messages only; re-reads a message named by an event and appends it to the open channel |
| tests/compliance.test.tsx | 12 | shows severity as a shape and a word beside confidence, and the protected flag; says when no severity is set; shows the system's proposal after an override and saves a new level with a reason; keeps a protected finding's severity for compliance reviewers; asks for a reason before removing protection; is not offered without req.protect; lists what waits for compliance, each protected requirement's sign-off, and exports the trail; explains itself to members who have no compliance permission, without loading the queue; is reachable by keyboard: every row link is focusable in order; shows dismissal reasons per category and pattern, surfaced patterns and suggestion outcomes; lets a project manager change the threshold; computes the acceptance rate from decided suggestions only |
| tests/components.test.tsx | 8 | renders title, content, and footer when open; does not render when closed; calls onClose when Close button is clicked; calls onClose when Escape key is pressed; preserves input focus across re-renders when typing (does not steal focus); traps focus between first and last focusable elements; renders tablist and switches tabs via keyboard navigation; shows notifications and allows manual and timed dismissal |
| tests/composer.test.tsx | 11 | drops the words the pattern supplies and its own punctuation; is null and names the missing slots while one is empty; sends only the chosen template's non-empty slots; keeps half-written criteria in a draft but only whole ones in a proposal; shows the sentence as it is written and proposes it; cannot propose until every slot is filled; saves a private draft every 5 seconds while there are changes; saves one draft at a time and keeps edits made during a save unsaved; will not propose with a half-written criterion and says which; shows similar requirements as hints, not verdicts; gives a viewer no composer at all |
| tests/discussion.test.tsx | 4 | shows the tally with reasons as information, the links and the thread; lets a stakeholder vote with a reason and comment; lets an analyst add a link to another requirement of the project; toggles watching and announces the pressed state |
| tests/findings.test.tsx | 5 | marks only the located spans and keeps the rest verbatim; shows category, confidence, the low-confidence marker and the requirements involved; filters by low confidence on the server; opens a finding side by side with the problem clause highlighted and its sources; says when there is nothing yet |
| tests/harness.test.tsx | 2 | renders and is queryable by role; supports user interaction |
| tests/insights.test.tsx | 6 | shows the counts and every number opens its filtered list; starts on the role's suggested view and filters on request; compares v1.1 with v1.0: added, changed with a diff, removed; freezes a labelled snapshot for those who manage the baseline; lists the rules with the default pinned and lets managers delete the others; shows who decides an item, with a link to the rules |
| tests/issues.test.tsx | 10 | reads who found it from the issue; shows open issues with who found them, their requirements and assignees; filters on the server by status and by 'assigned to me'; opens a new issue about chosen requirements; shows the discussion, with the app's question, and posts a comment; offers Propose change on each requirement, resolving the issue (US-33); closes the issue; lets only an issue manager edit labels and assignees; asks for two requirements for a conflict and posts the concern; needs one requirement for wording |
| tests/map.test.tsx | 10 | applies a delta that follows the snapshot and keeps known positions; returns null for a gap so the map re-fetches; applies a batch in revision order and skips deltas already included; draws a single-requirement finding as a badge on its node, not a loop; leaves unplaced nodes without a position for the layout; adds the new node and edge from a delta and says so in the feed; re-fetches the snapshot when a delta does not follow the revision held; ignores deltas of another project; shows the same data as tables; hides rejected and deprecated requirements until asked |
| tests/members-roles.test.tsx | 5 | says in one sentence what a role can and cannot do; lets a manager change a role inline, remove others, and leave as themself; shows roles as text to members who cannot manage them; creates a custom role from the permission checklist; keeps default roles read-only and offers Edit and Delete on custom ones |
| tests/members.test.tsx | 9 | never offers Owner or Admin; creates a code and shows it once, with the chosen expiry and approval; lists codes by hint with uses, and revokes; approves a join request with the role the manager picks; builds the join link from the code; sends a signed-out visitor with a link to sign-up with the code filled in; round-trips the brief and sends only changed fields; shows the Setup banner with the missing fields; builds the same graph every time |
| tests/quote-offsets.test.ts | 1 | maps textarea offsets back over CRLF |
| tests/requirements.test.tsx | 8 | shows printed ID, text, state with version, owner, origin and group; filters by state on the server; explains an empty list, and a failed extraction; flags items extraction was unsure about; says when ownership requests could not be loaded instead of showing none; hides Upload SRS from a viewer; shows it to a member with doc.upload, and live progress of a running upload; moves between tabs with the arrow keys |
| tests/result-card.test.tsx | 8 | lists each finding with the other requirement, severity, confidence and question; says a clean result can miss conflicts, never that it is verified; lets a member raise a concern the analysis missed (US-56); says it is waiting for budget; gives a readable reason when the analysis could not finish; falls back to the card's text when the run cannot be read; lets a contributor ask to own a requirement; lets the owner accept a pending request |
| tests/review.test.tsx | 11 | confirms a finding; asks why before dismissing; escalates without a reason left over from a cancelled dismissal; offers only the categories a pair can have when reclassifying; keeps the AI's category visible after a reclassification; says a protected finding is for compliance reviewers instead of offering buttons; lets a compliance reviewer act on a protected finding; offers reopen, not confirm, on a dismissed finding; records the answer to the question; shows the answer once given; filters by review state on the server |
| tests/root-redirect.test.tsx | 3 | takes a platform admin straight to creating the first workspace; shows anyone else how to join; still opens an existing workspace for a platform admin |
| tests/socket.test.ts | 10 | authenticates in the first frame and subscribes once ready; subscribes to watched channels by id, and again after a reconnect (US-29); delivers events to handlers; reconnects with backoff, re-subscribes and asks for a REST re-sync; does not reconnect after the server revoked the membership; refreshes an expired token and reconnects with the new one (4401); ends the session when the socket is refused and the refresh fails too; refreshes at most once until the server accepts a token; builds the ws URL from the API base; refreshes documents, and requirements when extraction finished |
| tests/srs.test.tsx | 4 | shows the readiness checklist with links to what blocks it, and generation stays disabled; reviews a draft: AI sections are labelled, requirement sections locked, publish waits for fidelity; lists published versions with exports and says what the export leaves out; links to the updated SRS and exports each baseline |
| tests/suggestions.test.tsx | 11 | shows three labelled options with trade-offs, confidence and both owners' preference; accepting opens the change editor pre-filled, linked to the issue; records a structured rejection, a deferral and a preference; says when suggestions are still being generated; regenerates with an instruction; refreshes when the suggestion is ready; opens pre-filled, links the suggestion and refuses unfilled placeholders; shows the unread count on the bell; groups by reason, links each item to its subject and marks it done; a notification event refreshes the inbox and the bell; previews a candidate threshold, then saves and re-analyses |
| tests/upload.test.tsx | 4 | renders upload form and shows baseline option only with baseline.manage permission; hides baseline option when user lacks baseline.manage; validates that a file must be selected before submit; renders status, progress bar for processing, and error for failed docs |
| tests/version-history.test.tsx | 3 | marks the words that changed and keeps the rest verbatim; handles added and removed tails; lists versions newest first, with who, the change request and the diff |
