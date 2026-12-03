<div align="center">
 
<img src="frontend/public/brand/coherespace-logo.png" alt="CohereSpace" width="420">
 
### Every requirement your team writes, checked against everything you already agreed.
 
CohereSpace is a shared workspace for software requirements. Upload an SRS or write requirements
together, and each new or changed one is checked against the agreed set for conflicts, duplicates,
ambiguity, gaps and dependencies. It asks clarifying questions, shows what a change would affect, and
leaves every decision to a person.
 
[**Live demo**](https://rcd-demo.indiasouthcentral.cloudapp.azure.com/) ·
[How it works](#how-it-works) ·
[Run it locally](#run-it-locally) ·
[Documentation](#documentation) ·
[Team](#about-the-project)
 
[![Backend CI](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/frontend-ci.yml)
[![E2E](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/e2e.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/e2e.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6B0AFF.svg)](LICENSE)
 
</div>
 
---
 
## The problem
 
Requirements rarely sit in one tidy document. They come up in meetings and chats, they change after
sign-off, and different people own different parts. Sooner or later two of them disagree:
 
> **REQ-014** (approved) A signed-in session shall stay open for **30 minutes** without activity.
>
> **REQ-031** (proposed) The app shall sign the user out after **5 minutes** of inactivity.
 
Nobody notices until a developer builds one and a tester checks the other. Comparing every pair by
hand doesn't scale: 200 requirements make almost 20,000 pairs.
 
CohereSpace flags REQ-031 the moment it is written, links it to REQ-014 and tells both owners. They
settle it in an issue, then in a reviewed change request, and the fix lands in a new baseline.
 
## What you can do with it
 
| Area | What CohereSpace gives you |
|---|---|
| **Bring in what you have** | Upload an SRS (PDF or Word) as proposals or as an already agreed baseline. Every requirement is pulled out with its printed ID. |
| **Write requirements well** | A composer built on [EARS](https://alistairmavin.com/ears/) patterns (*When…, While…, If…then…*) with live wording hints, similar existing requirements, a dry-run pre-flight check and an optional AI rewording. |
| **Catch problems as they appear** | Findings in five categories (**conflicting, duplicate, ambiguous, incomplete, dependent**), each with severity, confidence and a plain-language reason. Where wording is unclear, the owner gets a clarification question. |
| **See what a change affects** | Before a change is merged, an impact analysis lists the requirements it touches (up to two links away, each with a reason), the owners who must review it, and a risk rating from the consequence checks. The live map shows the same links visually, with a time slider through earlier revisions. |
| **Settle disagreements like code review** | Issues assigned to the people involved, then change requests with a word-level diff, consequence checks, reviews and a merge gate. AI-suggested fixes can be accepted, edited or rejected. |
| **Keep a clean record** | Frozen baselines you can compare and export (DOCX, PDF, Markdown), per-requirement history, and an updated SRS drafted from the approved baseline. |
| **Work as a team** | Workspaces, projects and channels with threads and mentions. Nine default roles plus custom roles, per-person permission changes, and compliance sign-off for protected requirements. |
 
### Key screens and design specs
 
| Screen | What it covers | Specification and wireframes |
|---|---|---|
| **Live map** | Requirements graph, colour-coded states, deltas, time slider and preview layer | [Feature deep-dive §6](docs/engineering/feature-deep-dive.md#6-us-14--live-requirements-map) · [Interface design §9](docs/planning/v5/IT314_RCD_Interface_Design_v5.md#9-the-live-requirements-map-us-14-us-50-us-55-fr-84-fr-85-fr-95-fr-96) |
| **Composer** | EARS templates, live wording hints, similar requirements and pre-flight check | [Interface design §5](docs/planning/v5/IT314_RCD_Interface_Design_v5.md#5-the-requirement-composer-us-30-us-51-fr-55-fr-81-to-fr-83-fr-93) · [Upload wireframe](docs/wireframes/upload-screen.pdf) |
| **Findings** | Category, severity, confidence and who found it (`AI`, `Rule` or `Person`) | [Feature deep-dive §4](docs/engineering/feature-deep-dive.md#4-us-05--detect-requirement-issues-5-category-classification) · [Findings](docs/wireframes/Findings%20List-screen.pdf) and [conflict review](docs/wireframes/Conflict%20Review-screen.pdf) wireframes |
| **Change requests** | Word diff, impact and consequence checks, reviews, clarifications and merge gate | [Feature deep-dive §7](docs/engineering/feature-deep-dive.md#7-us-34--consequence-checks-for-a-change-request) · [Interface design §7](docs/planning/v5/IT314_RCD_Interface_Design_v5.md#7-changing-a-requirement-change-editor-and-change-request-page-us-33-us-34-us-35-us-52-fr-62-to-fr-66-fr-88-fr-89) · [Clarification wireframe](docs/wireframes/Clarification-screen.pdf) |
| **Updated SRS** | Drafted from the approved baseline, fidelity check and DOCX/PDF/MD export | [Feature deep-dive §10](docs/engineering/feature-deep-dive.md#10-us-61--generate-the-updated-srs-with-the-llm-and-review-it) · [Interface design §8d](docs/planning/v5/IT314_RCD_Interface_Design_v5.md#8d-updated-srs-revision-5-us-61-us-41-us-59-fr-106-fr-107) |
 
## How it works
 
### The life of a requirement
 
```mermaid
flowchart LR
    A["Uploaded in an SRS<br/>or written in the composer"] --> B["Checked against the<br/>baseline and open proposals"]
    B --> C{"Anything found?"}
    C -- "no" --> D["Reviewed and approved"]
    C -- "yes" --> E["Finding, with a<br/>clarification question"]
    E --> F["Issue assigned to<br/>the owners involved"]
    F --> G["Change request:<br/>diff, impact, reviews"]
    G --> D
    D --> H["Baseline, exports<br/>and updated SRS"]
```
 
Every step after the check is a human decision, and each one is recorded. The analysis never
deletes, merges or rewrites a requirement on its own.
 
### How problems are found
 
Asking a language model about every possible pair is slow and expensive, and a similarity filter
alone misses contradictions that are worded differently. So candidate pairs come from several
signals, the model checks them in batches, and rules catch what both can miss.
 
```mermaid
flowchart TD
    R["New or changed requirement"] --> SIG
    subgraph SIG["Which pairs to check"]
        S1["Similar meaning<br/>(embeddings in pgvector, ≥ 0.60)"]
        S2["Shared key terms or<br/>opposite statements about one"]
        S3["Hand-off: one requirement<br/>uses what another sets up"]
    end
    SIG --> LLM["LLM classifies the pairs,<br/>up to 10 in one call"]
    R --> ONE["LLM checks the requirement alone<br/>(ambiguous, incomplete)"]
    R --> RULE["Rule checks on every pair:<br/>different limits, shall vs shall not,<br/>exclusive actors"]
    LLM --> F["Findings"]
    ONE --> F
    RULE --> F
    P["A person raises a concern"] --> F
```
 
- **Similarity is a hint, never a verdict.** It only decides which pairs the model looks at.
- **Rules catch what similarity misses.** *"Statements are kept for 7 years"* and *"Statements are
  deleted after 5 years"* barely look alike, but the numeric-limit rule flags them.
- **Every finding says where it came from** (AI, rule or person), so AI output is never mistaken
  for something a human approved.
- **The model sees the project.** Each prompt carries a short context pack: the project brief,
  glossary and the related requirements.
- **Two providers.** Google Gemini first, Groq if Gemini is unavailable. Replies are validated
  against a schema. Without an API key the app still runs extraction, candidates and rule checks.
 
### Architecture
 
```mermaid
flowchart LR
    B["Browser<br/>React SPA"] -- "HTTPS / WebSocket" --> C["Caddy<br/>TLS, static files"]
    C --> A["FastAPI<br/>REST + WebSocket"]
    A --> PG[("PostgreSQL 16<br/>+ pgvector")]
    A -- "jobs" --> RD[("Redis 7")]
    RD --> W["Celery worker<br/>parsing, embeddings,<br/>analysis, SRS drafts"]
    W --> PG
    W --> L["Gemini / Groq"]
    W -- "events" --> RD
    RD -- "pub/sub" --> A
```
 
Data changes only through REST. The WebSocket pushes events (new messages, analysis results, map
changes) to everyone viewing the project. Heavy work runs in Celery, so a 100-page SRS never blocks
the API.
 
## Results
 
Measured on our own benchmark: an SRS of 60 requirements with problems planted on purpose, 40
chat-style posts and 24 reworded pairs, with Groq `gpt-oss-120b`. Method and raw numbers are in
[`eval/reports/`](eval/reports/) and [`load/reports/`](load/reports/).
 
| What | Result |
|---|---|
| Requirements extracted from the planted SRS | **60 / 60**, every printed ID kept |
| Labelled problem pairs that reach the model | **56 / 57** (45 / 57 with similarity alone) |
| Recall across all five categories | **0.89**, conflicts **1.00** on both the tuning and held-out sets |
| Model calls for the 372 candidate pairs | **83**, by checking up to 10 pairs in one call |
| Rule checks | **16 / 16** reworded conflicts caught, **0** false alarms in 1,770 unrelated pairs |
| Updated SRS quotes each approved requirement once, word for word | **60 / 60** |
| Chat message to 50 members / map update to 50 open maps | p95 **28 ms** / **34 ms** |
 
Still weak: precision is 0.75 because the wider net also flags pairs nobody labelled, and
*dependent* findings are right only about half the time. Both are written up in
[`accuracy_hybrid.md`](eval/reports/accuracy_hybrid.md).
 
## Tech stack
 
| Layer | Tools |
|---|---|
| Frontend | React 18, TypeScript, Vite, TanStack Query, Cytoscape.js (map), CSS design tokens |
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Celery, Redis |
| AI and NLP | Google Gemini, Groq, Sentence-Transformers (`all-MiniLM-L6-v2`), pgvector, spaCy |
| Documents | PyMuPDF and python-docx to read SRS files; DOCX, PDF and Markdown export |
| Data | PostgreSQL 16 with pgvector |
| Testing | pytest, Vitest + React Testing Library, Playwright, k6 ([latest results](docs/testing/README.md)) |
| Delivery | Docker Compose, GitHub Actions, Caddy, deployed to an Azure VM whenever code on `main` changes |
 
## Try it
 
The [live demo](https://rcd-demo.indiasouthcentral.cloudapp.azure.com/) is open for sign-up: create
an account with your email, confirm it, and you get your own workspace. Create a project and upload an SRS.
If you don't have one, use [`srs_planted.docx`](eval/benchmark_v2/srs_planted.docx), our benchmark SRS with problems
planted on purpose.
 
## Run it locally
 
You need **Docker** with Compose v2. A Gemini or Groq API key is optional.
 
```bash
git clone https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector.git
cd AI-Requirements-Conflict-Detector
cp .env.example .env            # add GEMINI_API_KEY and/or GROQ_API_KEY if you have them
docker compose up --build       # or: make up (runs in the background; make logs to follow)
```
 
The web app opens at http://localhost:5173 and the API docs at http://localhost:8000/docs.
Locally, sign-up is invite-only, so create a first account:
 
```bash
make seed-demo                                        # demo workspace, one member per role (prints the password)
make create-admin email=you@example.com name="You"    # or a fresh platform admin who creates a workspace
```
 
To allow open sign-up as on the demo, set `OPEN_SIGNUP_ENABLED=true`. With `SMTP_HOST` empty, the
confirmation e-mail is printed in the backend log. Every setting is explained in
[`.env.example`](.env.example), and production setup in the [DevOps guide](docs/engineering/devops-guide.md).
 
<details>
<summary><b>Running the tests</b></summary>
 
```bash
make check                                       # backend: ruff, mypy and pytest inside Docker (what CI runs)
cd frontend && npm install && npm run test:run   # frontend unit and component tests
cd e2e && npm install && npx playwright test     # end-to-end, needs the stack running
```
 
Database tests skip themselves when Postgres isn't reachable; set `REQUIRE_DB=1` to make that a
failure, as CI does. Tests that call a real model are marked `llm` and excluded by default.
 
</details>
 
## Repository layout
 
```
backend/
  app/
    api/                HTTP routes: validate, check permissions, call a service
    services/, core/    business logic, auth, permissions, config and Celery
    models/, schemas/   database models and request/response contracts
    ingestion/          PDF and DOCX parsing, requirement extraction
    embeddings/         embeddings, candidate pairs (similarity, shared terms, hand-off)
    search/             rule-based cross-checks, similar requirements
    classification/     LLM client, versioned prompts, classifiers
    context/            project brief and the context pack sent with prompts
    clarification/      clarification questions
    consequences/       impact analysis and checks run on a change request
    lint/, intake/      wording hints and EARS templates for the composer
    graph/              live map snapshots and the change log
    srs/, export/       updated SRS, fidelity check, DOCX/PDF/MD export
    suggestions/        AI-suggested fixes for findings
    notifications/      inbox and notifications
    realtime/           WebSocket gateway and Redis event bus
  alembic/              database migrations
  tests/                unit and integration tests, mirroring app/
frontend/
  public/brand/         CohereSpace logo and app icons
  src/features/         one folder per screen: composer, findings, map, changes, issues, srs, ...
  tests/                Vitest and React Testing Library specs
e2e/                    Playwright journeys (joining and upload, collaboration, change request, a11y)
eval/, load/            accuracy benchmark and load tests, with reports
sample_docs/            a sample SRS with planted conflicts and its labelling guide
docs/                   specifications, design, contracts, planning, QA and wireframes
.github/                CI and deployment workflows, CODEOWNERS, issue and PR templates
```
 
## Project status
 
**Complete** — IT314 Autumn 2026–27. Final submission on 3 Dec 2026, against `main` at `782fad8` (#157); detail in
[`docs/engineering/project-status.md`](docs/engineering/project-status.md).
 
- [x] Requirements (FR-01–FR-107, NFR-01–NFR-39, DR-01–DR-25), 61-story backlog, sprint plan (revision 5)
- [x] Sprint 0–1: tenancy, roles and permissions, join codes, project context, upload, extraction
- [x] Sprint 2: issue detection (embeddings, candidates, LLM classification), channels and real-time messaging, custom roles
- [x] Sprint 3 (Checkpoint 1): composer with EARS templates, live analysis, live requirements map, finding review
- [x] Sprint 4: issues, raise a concern, PR-style change requests with consequence checks, review and merge, version history
- [x] Sprint 5 (Checkpoint 2): AI suggestions with feedback, decision rules, rule-based cross-checks, notifications, dashboard, baselines
- [x] Sprint 6: LLM-generated updated SRS with fidelity check, DOCX/PDF/Markdown export, open-items report, compliance protection, severity, timeline, change log, map preview and time slider, discussion and votes
- [x] Deployment: Azure VM, deploy on push to `main` once backend CI, frontend CI and E2E pass
- [x] Sprint 7 final push (#131–#157): post-review fixes, hybrid candidates and the hand-off check, open sign-up, coverage, CohereSpace rebrand
- [x] Tests on `782fad8`: backend 4,790 passed (99% statements), frontend 660 passed (99.23% statements, 98.00% branches), E2E 31 passed / 3 skipped — [test results](docs/testing/README.md)
- [x] Final submission (3 Dec 2026): sprint details and testing documents in [`docs/final-submission/`](docs/final-submission/README.md)
- [ ] Final demo (Week 14)
 
## Documentation
 
Start at **[docs/engineering/INDEX.md](docs/engineering/INDEX.md)**, the full catalogue of
engineering documents, or [docs/README.md](docs/README.md) for the planning documents. The ones
most people need:
 
- **Product and requirements**: [overview](docs/engineering/overview.md),
  [feature catalogue](docs/engineering/feature-catalog.md),
  [requirements specification](docs/engineering/requirements-spec.md),
  [task breakdown](docs/engineering/task-breakdown.md) and the
  [v5 planning documents](docs/planning/v5/) (backlog, sprint plan, interface design)
- **Design**: [system design](docs/engineering/system-design.md),
  [architecture](docs/engineering/architecture.md),
  [object design](docs/engineering/object-design.md),
  [diagrams](docs/engineering/diagrams.md),
  [data model](docs/engineering/data-model.md),
  [API reference](docs/engineering/api-reference.md),
  [interface contracts](docs/contracts/),
  [roles and permissions](docs/engineering/roles-and-access.md) and
  [UI wireframes](docs/wireframes/README.md)
- **AI**: [conflict detection strategy](docs/engineering/conflict-detection-strategy.md),
  [AI providers](docs/engineering/ai-providers.md),
  [ingestion design](docs/ingestion-design.md),
  [classification design](docs/classification-design.md) and
  [clarification and impact design](docs/clarification-impact-design.md)
- **Decisions**: the [decision log](docs/engineering/decision-log.md), 37 short records of what we
  chose and why
- **Quality**: [test results and evidence](docs/testing/README.md), [test plan](docs/engineering/test-plan.md),
  [final-submission testing documents](docs/final-submission/README.md), [QA checklists](docs/qa/),
  [usability sessions](docs/usability/s2-sessions.md), [technical spikes](docs/spikes/) and
  [sample SRS fixtures](sample_docs/)
- **Running it**: [DevOps guide](docs/engineering/devops-guide.md) and
  [migration runbook](docs/engineering/migration-runbook.md)
 
## About the project
 
CohereSpace was built by a team of ten for **IT314 Software Engineering** at Dhirubhai Ambani
University (Autumn 2026). It started as a tool that checks one uploaded SRS and grew over the
semester into a workspace for writing, reviewing and approving requirements together.
 
Who built what is in [Team and areas of ownership](docs/engineering/project-status.md#4-team-and-areas-of-ownership)
and [CODEOWNERS](.github/CODEOWNERS). The project's history, sprint by sprint, is in
[history.md](docs/engineering/history.md).
 
## License
 
Released under the [MIT License](LICENSE).
 