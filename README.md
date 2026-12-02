<div align="center">

<img src="frontend/public/brand/coherespace-logo.png" alt="CohereSpace" width="420">

### Every requirement your team writes, checked against everything you already agreed.

CohereSpace is a shared workspace for software requirements. Your team writes requirements together,
and each new or changed one is checked against the agreed set for conflicts, duplicates and gaps
before it causes rework. People make every decision. The analysis only points things out.

[**Live demo**](https://rcd-demo.indiasouthcentral.cloudapp.azure.com/) ·
[How it works](#how-it-works) ·
[Run it locally](#run-it-locally) ·
[Documentation](#documentation) ·
[Team](#about-the-project)

[![Backend CI](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/frontend-ci.yml)
[![E2E](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/e2e.yml/badge.svg)](https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector/actions/workflows/e2e.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6B0AFF.svg)](#license)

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

CohereSpace catches REQ-031 the moment it is written, links it to REQ-014, tells both owners, and
gives them a place to settle it. That place is an issue, then a reviewed change request, and in the
end a new baseline.

## What you can do with it

| Area | What CohereSpace gives you |
|---|---|
| **Write requirements well** | A composer built on [EARS](https://alistairmavin.com/ears/) patterns (*When…, While…, If…then…*) with live wording hints, similar existing requirements, a dry-run pre-flight check and an optional AI rewording. |
| **Catch problems as they appear** | Each new or edited requirement is compared with the baseline and open proposals. Findings come in five categories (**conflicting, duplicate, ambiguous, incomplete, dependent**) with severity, confidence and a plain-language reason. |
| **See the whole picture** | A live map of every requirement and how they relate. It updates for everyone at once, has a time slider back through earlier revisions, and shows what a proposed change would add or remove before it is merged. |
| **Settle disagreements like code review** | Findings turn into issues assigned to the people involved. A fix goes through a change request with a word-level diff, consequence checks, reviews and a merge gate. AI-suggested fixes can be accepted, edited or rejected. |
| **Talk where the work is** | Project channels with threads and mentions. A requirement posted in a channel gets its analysis result attached. |
| **Keep a clean record** | Frozen baselines you can compare and export (DOCX, PDF, Markdown), an open-items report, per-requirement version history, and an updated SRS drafted from the approved baseline. |
| **Control who does what** | Workspaces, projects and invite-only joining with codes. Nine default roles (Owner, Project Manager, Business Analyst, Developer, QA, Compliance Reviewer and others) plus custom roles. Protected requirements need a compliance sign-off. |

### Key screens and design specs

| Screen | What it covers |
|---|---|
| **Live map** | Requirements graph, colour-coded states, deltas, time slider and preview layer |
| **Composer** | EARS templates, live wording hints, similar requirements and pre-flight check |
| **Findings** | Category, severity, confidence and provenance (`AI`, `Rule` or `Person`) |
| **Change requests** | Word diff, consequence checks, reviews, clarifications and merge gate |
| **Updated SRS** | Drafted from approved baseline, fidelity check and DOCX/PDF/MD export |

Specs and wireframes: [Feature deep-dive](docs/engineering/feature-deep-dive.md),
[Interface design (v5)](docs/planning/v5/IT314_RCD_Interface_Design_v5.md), and
[UI wireframes](docs/wireframes/README.md)
([Upload](docs/wireframes/upload-screen.pdf),
[Findings list](docs/wireframes/Findings%20List-screen.pdf),
[Conflict review](docs/wireframes/Conflict%20Review-screen.pdf),
[Clarification](docs/wireframes/Clarification-screen.pdf)).

## How it works

### The life of a requirement

```mermaid
flowchart LR
    A["Written in the composer<br/>or extracted from an SRS"] --> B["Analysed against the<br/>baseline and open proposals"]
    B --> C{"Anything found?"}
    C -- "no" --> D["Reviewed and approved"]
    C -- "yes" --> E["Finding, with a<br/>clarification question"]
    E --> F["Issue assigned to<br/>the owners involved"]
    F --> G["Change request:<br/>diff, checks, reviews"]
    G --> D
    D --> H["Baseline, exports<br/>and updated SRS"]
```

Every step after the analysis is a human decision, and each one is recorded. The analysis never
deletes, merges or rewrites a requirement on its own.

### How problems are found

Asking a language model about every possible pair is slow and expensive, and a similarity filter
alone misses contradictions that are worded differently. CohereSpace runs three layers:

```mermaid
flowchart TD
    R["New or changed requirement"] --> E["Embedding<br/>(all-MiniLM-L6-v2, runs locally)"]
    E --> N["Nearest neighbours in pgvector<br/>(similarity ≥ 0.60, top 10)"]
    R --> X["Attribute extraction<br/>(subject, metric, limit, condition, actor)"]
    X --> RC["Rule checks, whatever the similarity:<br/>different limits, shall vs shall not,<br/>exclusive actors, unbounded vs bounded"]
    N --> P["LLM classifies each candidate pair"]
    R --> S["LLM checks the requirement alone<br/>(ambiguous, incomplete)"]
    P --> F["Findings"]
    S --> F
    RC --> F
    H["A person raises a concern"] --> F
```

- **Similarity is a hint, never a verdict.** A high score only decides which pairs the model looks at.
- **Rules catch what similarity misses.** *"Statements are kept for 7 years"* and *"Statements are
  deleted after 5 years"* barely look alike, but the numeric-limit rule flags them.
- **Every finding says where it came from** (AI, rule or person). AI output is marked differently
  in the interface from anything a human approved.
- **The model sees the project.** Each prompt carries a bounded context pack: the project brief,
  glossary and the related requirements.
- **Two providers.** Google Gemini first, Groq if Gemini is unavailable. Replies are validated
  against a schema, and each project has a monthly call budget. Without an API key the app still
  runs embeddings, candidates and rule checks.

### Architecture

```mermaid
flowchart LR
    B["Browser<br/>React SPA"] -- "HTTPS / WebSocket" --> C["Caddy<br/>TLS, static files"]
    C --> A["FastAPI<br/>REST + WebSocket"]
    A --> PG[("PostgreSQL 16<br/>+ pgvector")]
    A -- "jobs" --> RD[("Redis 7")]
    RD --> W["Celery worker<br/>parsing, embeddings,<br/>analysis, SRS drafts"]
    BT["Celery beat<br/>scheduled resumes"] --> RD
    W --> PG
    W --> L["Gemini / Groq"]
    W -- "events" --> RD
    RD -- "pub/sub" --> A
```

REST is the only way to change data. The WebSocket only pushes events (new messages, analysis
results, map changes), fanned out through Redis so several API processes stay in sync. Heavy work
runs in Celery, so uploading a 100-page SRS never blocks the API.

More detail: [system design](docs/engineering/system-design.md) ·
[conflict detection strategy](docs/engineering/conflict-detection-strategy.md) ·
[AI providers](docs/engineering/ai-providers.md) · [data model](docs/engineering/data-model.md)

## Results

We measured on a benchmark of our own: an SRS of 60 requirements with conflicts planted on purpose,
40 chat-style posts and 24 reworded pairs. Full method and raw numbers are in
[`eval/reports/`](eval/reports/) and [`load/reports/`](load/reports/).

| What | Result |
|---|---|
| Requirements extracted from the planted SRS (PDF/DOCX) | **60 / 60**, every printed ID kept |
| Conflicts found among pairs the model was shown¹ | **4 / 4** (document), **12 / 12** (chat posts), one false alarm in total |
| Duplicates found (F1)¹ | **0.91** (document), **0.80** (posts) |
| Rule checks | **16 / 16** reworded conflicts caught; **0** false alarms across 1,770 non-conflicting pairs |
| Updated SRS: approved requirements quoted exactly once and word for word | **60 / 60** |
| Chat message delivered to 50 members | p95 **28 ms** |
| Live map update reaching 50 open maps | p95 **34 ms** |
| Map with 500 requirements and 2,250 links | no frame slower than 100 ms |

<sub>¹ Groq `gpt-oss-120b`, project context on. Gemini runs are still to be measured. Load tests ran on one laptop (i5, 8 GB).</sub>

Where it is weaker, honestly: the similarity filter lets through only about half of the
differently-worded conflicts, which is why the rule layer exists. *Dependent* is the weakest
category. The model flags *ambiguous* too eagerly. And opening the 500-requirement map in 50
browsers at the same moment is slow (p95 16 s). Each of these is written up with its cause in the
reports above.

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | React 18, TypeScript, Vite, TanStack Query, Cytoscape.js (map), hand-written CSS with design tokens |
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Background work | Celery + Redis, Redis pub/sub for real-time events |
| AI and NLP | Google Gemini (primary), Groq (backup), Sentence-Transformers, pgvector, spaCy |
| Documents | PyMuPDF and python-docx (reading SRS files); DOCX, PDF and Markdown export |
| Data | PostgreSQL 16 with pgvector |
| Testing | pytest, Vitest + React Testing Library, Playwright, k6 load tests |
| Delivery | Docker Compose, GitHub Actions, Caddy (automatic HTTPS), one Azure VM |

## Run it locally

You need **Docker** with Compose v2. A Gemini or Groq API key is optional. Without one, everything
except the AI classification and suggestions still works.

```bash
git clone https://github.com/ParthAgrawal-07/AI-Requirements-Conflict-Detector.git
cd AI-Requirements-Conflict-Detector
cp .env.example .env            # add GEMINI_API_KEY and/or GROQ_API_KEY if you have them
docker compose up --build       # or: make up
```

| Service | Address |
|---|---|
| Web app | http://localhost:5173 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health check | http://localhost:8000/health/ready |

Sign-up is invite-only: an account is created together with a join code. Start with one of these:

```bash
make seed-demo                                        # demo workspace, one member per role (prints the password)
make create-admin email=you@example.com name="You"    # or a fresh platform admin who creates a workspace
```

<details>
<summary><b>Running the tests</b></summary>

```bash
make check                                  # backend: ruff, mypy and pytest inside Docker (what CI runs)
cd frontend && npm install && npm run test:run   # frontend unit and component tests
cd e2e && npm install && npx playwright test     # end-to-end, needs the stack running
```

Database tests skip themselves when Postgres isn't reachable; set `REQUIRE_DB=1` to make that a
failure, as CI does. Tests that call a real model are marked `llm` and excluded by default.

</details>

<details>
<summary><b>Main settings in <code>.env</code></b></summary>

| Variable | What it does |
|---|---|
| `LLM_PROVIDER`, `LLM_FALLBACK_PROVIDER` | `gemini` and `groq` by default |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Model keys; leave empty to run without AI classification |
| `SIMILARITY_THRESHOLD_DEFAULT`, `CANDIDATE_TOP_K` | How many neighbours each requirement is compared with (0.60, 10) |
| `LLM_PLATFORM_MONTHLY_CALLS` | Monthly model-call budget |
| `JWT_SECRET`, `JOIN_CODE_PEPPER` | Must be changed for any shared deployment |
| `MAX_UPLOAD_SIZE_MB` | Upload limit (25 MB) |

Every variable is explained in [`.env.example`](.env.example). Production setup is in the
[DevOps guide](docs/engineering/devops-guide.md).

</details>

## Repository layout

```
.github/             CI/Azure deployment workflows, ownership rules and templates
backend/
  app/
    api/             HTTP routes: validate, check permissions, call a service
    services/, core/ business logic, auth, permissions, config, logging and Celery
    models/, schemas/ SQLAlchemy models and Pydantic request/response contracts
    ingestion/       PDF and DOCX parsing, requirement segmentation
    embeddings/      embeddings, pgvector search, candidate pairs
    search/          rule-based cross-checks, similar requirements
    classification/  LLM client, versioned prompts, classifiers
    clarification/   clarification questions, change impact
    consequences/    checks run on a change request
    context/         project brief and context helpers
    lint/, intake/   wording hints and EARS templates for the composer
    graph/           live map snapshots, deltas and the written change log
    srs/, export/    updated SRS generation, fidelity check, DOCX/PDF/MD export
    notifications/   in-app notifications and delivery hooks
    suggestions/     AI rewrite suggestions from findings
    realtime/        WebSocket gateway and Redis event bus
  alembic/           database migrations
  tests/             about 2,200 test functions, mirroring app/
frontend/
  public/brand/      CohereSpace horizontal banner and transparent app icons (32–512 px)
  src/features/      one folder per screen: composer, findings, map, changes, issues, srs, ...
  tests/             Vitest and React Testing Library specs
e2e/                 Playwright journeys (join and upload, collaboration, change request, a11y)
eval/                accuracy benchmark, NLI/prompt evals, scripts and reports
load/                k6 load tests and reports
sample_docs/         sample SRS documents and planted-conflict labelling fixtures
docs/                engineering specs, contracts, v5 planning, QA, spikes and wireframes
```

## Documentation

Start at **[docs/engineering/INDEX.md](docs/engineering/INDEX.md)** (engineering catalogue and
change-impact matrix) or **[docs/README.md](docs/README.md)** (planning documents index).
Additional references not already linked above:

- **Product & planning**: [Product overview](docs/engineering/overview.md),
  [feature catalogue](docs/engineering/feature-catalog.md),
  [requirements specification](docs/engineering/requirements-spec.md),
  [task breakdown](docs/engineering/task-breakdown.md) and the
  [v5 planning suite](docs/planning/v5/)
- **Architecture & contracts**: [Architecture](docs/engineering/architecture.md),
  [object design](docs/engineering/object-design.md),
  [diagrams](docs/engineering/diagrams.md),
  [API reference](docs/engineering/api-reference.md),
  [roles and permissions](docs/engineering/roles-and-access.md),
  [interface contracts](docs/contracts/) and the
  [decision log](docs/engineering/decision-log.md) (`ADR-01`–`ADR-37`)
- **Module designs & spikes**: [Ingestion design](docs/ingestion-design.md),
  [classification design](docs/classification-design.md),
  [clarification & impact design](docs/clarification-impact-design.md) and
  [technical spikes](docs/spikes/)
- **Quality, history & samples**: [Test plan](docs/engineering/test-plan.md),
  [migration runbook](docs/engineering/migration-runbook.md),
  [QA checklists](docs/qa/),
  [usability sessions](docs/usability/s2-sessions.md),
  [project history](docs/engineering/history.md) and
  [sample SRS fixtures](sample_docs/)

## About the project

CohereSpace was built by a team of ten for **IT314 Software Engineering** at
Dhirubhai Ambani University (Autumn 2026). It started as a tool that checks one uploaded SRS and
grew over one semester of two-week sprints into a workspace for writing, reviewing and approving requirements together.

Who built what is in **[Team and areas of ownership](docs/engineering/project-status.md#4-team-and-areas-of-ownership)** (and [CODEOWNERS](.github/CODEOWNERS)).

## License

Released under the [MIT License](LICENSE).
