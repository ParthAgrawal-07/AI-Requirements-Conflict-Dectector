# API Documentation

**Planned FastAPI Endpoints**

| | |
|---|---|
| **Base path** | `/api/v1` |
| **Auth** | Bearer JWT (FR-37) on every endpoint except `/auth/login`, `/auth/signup`, `/auth/register`, `/auth/register/verify`, `/auth/signup-options`, `/auth/refresh` and `/auth/logout`. Every route also declares the **permission** it needs (`roles-and-access.md`) |
| **Status** | 189 HTTP operations and the `/ws` WebSocket are implemented on `main` (`782fad8`, 3 Dec 2026); the full list is generated in [Appendix A](#appendix-a--every-implemented-operation). Section 0 details the Sprint 0–1 endpoints; sections 1+ are the original design and may differ from the code, which wins. The live schema is at `/docs` on a running backend |

---

## 0. Implemented endpoints (Sprint 0–1)

`{w}` = workspace id, `{p}` = project id. "Needs" is the permission from the catalogue; a caller who is
**not a member** of the workspace always gets **404** (never 403), and an unknown id is 404 too.

| Method & Path | Needs | Purpose | Story |
|---|---|---|---|
| `POST /auth/login` | public | Authenticate, issue JWT | US-19 |
| `POST /auth/signup` | public (+ a join code) | Create an account **with a join code**; rate-limited | US-19 |
| `POST /auth/register` | public (404 unless `OPEN_SIGNUP_ENABLED`) | Open sign-up, step 1: e-mail a verification link; rate-limited | ADR-37, FR-43 |
| `POST /auth/register/verify` | public (the e-mailed token; 404 unless `OPEN_SIGNUP_ENABLED`) | Step 2: create the account and a **new workspace it owns**, sign in | ADR-37, FR-43 |
| `GET /auth/signup-options` | public | `{ "open_signup": bool }` — whether the sign-in screen offers "Create account" | ADR-37 |
| `POST /auth/refresh` | refresh cookie | Silent re-login: a new access token, and a rotated cookie | US-19 |
| `POST /auth/logout` | refresh cookie (optional) | Revoke this browser's session and clear the cookie | US-19 |
| `GET /auth/me` | signed in | The user and every workspace they belong to, with their role in each | US-19, US-24 |
| `GET /me/permissions?project={p}` or `?workspace={w}` | signed in | The caller's effective permissions there (drives the UI; never the gate) | US-27 |
| `POST /workspaces` | platform admin (or any user if `ALLOW_USER_WORKSPACE_CREATION`) | Create a workspace; you become its Owner | US-24 |
| `GET /workspaces` | signed in | The caller's workspaces with their role | US-24 |
| `GET /workspaces/{w}` | `view` | One workspace | US-24 |
| `PATCH /workspaces/{w}` | `workspace.manage` | Rename (names are not unique) | US-24 |
| `POST /workspaces/{w}/projects` | `project.manage` | Create a project (starts in `setup`) | US-24 |
| `GET /workspaces/{w}/projects` | `view` | List projects (`include_archived`, `limit`, `offset`) | US-24 |
| `GET /projects/{p}` | `view` | One project, incl. `status` and `analysis_enabled` | US-24 |
| `PATCH /projects/{p}` | `project.manage` | Edit name, description, thresholds, budget, approvals, chat detection. **Not** the status | US-24 |
| `POST /projects/{p}/documents` | `doc.upload` (proposals) / `baseline.manage` (baseline) | Upload an SRS, queue extraction | US-01 |
| `GET /projects/{p}/documents` | `view` | List the project's documents | US-03 |
| `GET /documents/{id}` | `view` | Document status and progress | US-03 |
| `GET /projects/{p}/requirements` | `view` | Paginated, searchable, filterable requirement list | US-04 |

**Changed from Sprint 1 (old plan):** `POST /documents`, `GET /documents` and `GET /documents/{id}/requirements`
no longer exist; documents belong to a project, and requirements are listed per project
(`GET /projects/{p}/requirements?document_id=`). `GET /documents/{id}` is unchanged apart from new fields.

### `POST /auth/login`  *(US-19)*

OAuth2 password form (`username` = e-mail). One answer, `401 invalid_credentials`, for an unknown e-mail, a wrong
password and a deactivated account. `429 too_many_requests` with `Retry-After` after 10 attempts per minute per e-mail
(`LOGIN_ATTEMPTS_PER_MINUTE`) or 30 per client address (`LOGIN_IP_ATTEMPTS_PER_MINUTE`, NFR-35); attempts are counted
before the password is checked, so a correct password past the limit is refused too. A password longer than 128
characters is refused without being hashed.

### `POST /auth/signup`  *(US-19)*

```
Request:  { "email", "password" /* ≥ 12 chars */, "full_name", "code" /* join code or invite token */ }
Response 201:
{ "access_token", "token_type": "bearer", "expires_in",
  "user": { "id", "email", "full_name", "platform_role": null, "is_active", "created_at" },
  "join_status": "joined" | "pending_approval",   // pending: a manager must approve the join request
  "workspace_id": "uuid" | null }
```

The account and its membership are created in **one transaction**: an invalid, expired, used-up or revoked code
creates nothing. Errors: `400 weak_password`; **`400 signup_refused`** — returned both for an unusable code (invalid, expired,
used-up, revoked) and for an e-mail that already has an account, with the *same* status, code and message, so the
endpoint cannot be used to find out which e-mails are registered (existing users sign in and enter the code
instead); `429 too_many_requests` with `Retry-After` (5 attempts per minute per client address and per e-mail —
`SIGNUP_ATTEMPTS_PER_MINUTE`; behind a reverse proxy set `TRUSTED_PROXY_HOPS`). If Redis is unreachable the limit
falls back to a per-process counter instead of failing sign-up.

### Open sign-up with e-mail verification: `POST /auth/register`, `POST /auth/register/verify`  *(ADR-37, FR-43)*

Both answer **`404 not_found`** unless the deployment sets `OPEN_SIGNUP_ENABLED=true`.

```
POST /auth/register
Request:  { "email", "password" /* >= 12 chars */, "full_name", "workspace_name" /* 1-120 chars */ }
Response 202: { "status": "verification_sent", "expires_in_hours": 24 }

POST /auth/register/verify
Request:  { "token" }            /* from the link {APP_BASE_URL}/verify-email?token=... */
Response 201: same shape as POST /auth/signup, with "join_status": "joined" and the new "workspace_id"
              + Set-Cookie: rcd_refresh (signed in)
```

`/register` creates **no account**. It stores a pending registration and e-mails a single-use link valid for
`EMAIL_VERIFICATION_TTL_HOURS` (default 24). The answer is the same `202` whether or not the address already has an
account; an existing address is e-mailed a "sign in instead" note, not a link. Errors: `400 weak_password`, `422` for a
blank name, `429 too_many_requests` (shares the per-address and per-e-mail budget of `POST /auth/signup`).

`/register/verify` creates the user, the workspace and the user's **Owner** membership in one transaction (audited as
`workspace_created`); the user is never a platform admin and never joins an existing workspace. Errors:
`400 verification_invalid` (unknown, used or expired link: one answer for all three), `400 signup_refused` if the
address got an account another way in the meantime, `429` per client address (`LOGIN_IP_ATTEMPTS_PER_MINUTE`).

`GET /auth/signup-options` → `{ "open_signup": true | false }` (public): the SPA shows the "Create account" tab only
when it is true. Join codes work either way.

### Refresh cookie: `POST /auth/refresh`, `POST /auth/logout`  *(US-19)*

Login and sign-up also set `rcd_refresh`: HttpOnly, `Path=/api/v1/auth`, `SameSite` from `REFRESH_COOKIE_SAMESITE`
(default `lax`), `Secure` outside development/test, lifetime `REFRESH_TOKEN_EXPIRE_DAYS` (default 14). The access token
stays in the response body and in the SPA's memory only.

```
POST /auth/refresh      Cookie: rcd_refresh=…   X-Requested-With: <any>
Response 200: { "access_token", "token_type": "bearer", "expires_in" }   + Set-Cookie: a new rcd_refresh

POST /auth/logout       Cookie: rcd_refresh=… (optional)   X-Requested-With: <any>
Response 204            + Set-Cookie: rcd_refresh cleared
```

Each refresh token is **single-use**: refreshing rotates it. A token presented again more than 30 s after its first
use means two parties hold it, so the whole session (every token since that sign-in) is revoked; within 30 s it is
answered normally (two tabs share one cookie). Logout revokes the session. The account's active flag is re-read on
every refresh. Errors: `401 session_expired` (missing, expired, revoked or replayed; the cookie is cleared — sign in
again); `403` without `X-Requested-With` (a custom header forces a CORS preflight, so other sites cannot trigger these
routes); `503 session_store_unavailable` when Redis is down (refresh fails closed). Logout always answers 204.

Clients send these four routes with `credentials: "include"`; the API answers CORS with
`Access-Control-Allow-Credentials: true` for the origins in `CORS_ALLOWED_ORIGINS`.

### `GET /me/permissions`  *(US-27)*

```
GET /me/permissions?project=<uuid>          (or ?workspace=<uuid>)
Response 200: { "workspace_id", "project_id" | null,
                "role": { "id", "name", "is_default" },       // effective role: the project override if any
                "permissions": ["view", "doc.upload", ...],   // sorted catalogue names
                "protected_only": ["finding.review"] }        // held for protected requirements only
```

`400 scope_required` if neither parameter is given; `404` if the caller is not a member.

### Projects  *(US-24)*

`POST /workspaces/{w}/projects` body: `name` (required, ≤ 120), optional `description`, `similarity_threshold`
(0–1, default 0.75), `confidence_threshold` (0–1, default 0.5), `llm_budget_monthly_calls` (default 2000),
`required_approvals` (1–3, default 1), `chat_detection_enabled` (default false). Response `201` + `Location`.
Unknown fields — notably `status` — are rejected with `422`: a project becomes `active` by confirming its
context (US-60), never by sending a flag. `409` if the workspace already has a project with that name.

While a project is in `setup`, `analysis_enabled` is `false`: analysis, the composer and change requests are
refused with **`409 project_in_setup`** (the message names the missing context fields). Uploading the initial
SRS and extracting its requirements is allowed in setup.

### Project context  *(US-60)*

Brief schema, field states and drafting rules: [`docs/contracts/composer-and-context.md`](../contracts/composer-and-context.md).

| Method & path | Permission | Purpose |
|---|---|---|
| `GET /projects/{p}/context` | `view` | Newest version, per-field `{filled, status}`, `missing_fields` labels, `required_confirmed` / `required_total` |
| `PUT /projects/{p}/context` | `project.context` | `{fields: {...changed columns}, confirm: [field...], reason}` → new version; `activated: true` when the last required field is confirmed; `open_findings_to_rerun` after an edit of an active project |
| `GET /projects/{p}/context/versions` | `view` | Version history, newest first (paginated) |
| `POST /projects/{p}/context/draft` | `project.context` | `{document_id}` → draft the unconfirmed fields from a processed document (`409` if it is not `done`) |
| `GET /composer/templates` | signed in | The EARS templates, slots and examples for the composer |

`PUT` errors (`400`): `context_field_empty` (confirming an empty field), `context_empty`, `context_required_field_empty`
(emptying a required field of an active project), `context_reason_required` (editing an active project without a
reason). `409` if the project is archived.

`GET /projects/{p}/requirements` items also carry `section_heading`, `needs_review` and `review_reasons` (US-02: items
segmentation was unsure about are surfaced, never dropped). `document_id` is null for a requirement that was posted
rather than extracted.

### Drafts and requirement posts  *(FR-81, US-30 backend — Sprint 2)*

Contract: [`docs/contracts/composer-and-context.md`](../contracts/composer-and-context.md) §3.

| Method & path | Permission | Purpose |
|---|---|---|
| `GET /me/drafts?project=` | signed in (must still `view` the project) | Your drafts, newest first |
| `POST /me/drafts` | signed in (must still `view` the project) | `{project_id, fields}` → `201`; `409 too_many_drafts` after 50 in a project |
| `GET /me/drafts/{id}` | signed in, author only | One draft (`404` for anyone else) |
| `PATCH /me/drafts/{id}` | signed in, author only | Autosave: replace `fields` |
| `DELETE /me/drafts/{id}` | signed in, author only | `204` |
| `POST /channels/{c}/requirement-posts` | `req.propose` | `{fields, draft_id?, supersedes?, source_suggestion_id?}` → `201 {message, requirement}`: a card plus a Proposed requirement; `409` if the channel is archived, `409 project_in_setup` while the project is in setup; rate-limited like messages |

*From an accepted suggestion (US-45, Sprint 5).* `POST /projects/{p}/requirements` (the composer's *Propose*) and the
channel route take the same two optional fields. `supersedes` names the poster's own Proposed (or Under review)
requirement: the new post rejects it with "Superseded by REQ-n", audited. `source_suggestion_id` needs `supersedes`
(`400 supersedes_required`) and an acceptance of that suggestion by the poster on record. Errors:
`403` when the poster does not own the requirement, `409 not_a_proposal` when it is past review,
`400 unknown_requirement`, plus the suggestion errors listed under change requests. A statement that still holds
`[TBD — confirm]` is `400 tbd_unfilled`.

### Change requests  *(US-33, FR-62, FR-89, FR-98 — Sprint 4)*

A change request (`RCR-n`, numbered per project) proposes new text for one requirement (`modify`) or its removal
from the baseline (`deprecate`). It records `base_version`, the version the proposer read, and starts at
`proposal_revision` 1. Review and merge (US-35) build on these routes.

| Method & path | Permission | Purpose |
|---|---|---|
| `POST /requirements/{id}/change-requests` | `rcr.open` | `{kind?, proposed_body?, reason, base_version?, resolves?, draft?, source_suggestion_id?}` → `201` change request |
| `GET /projects/{p}/change-requests?status=&requirement=&limit=&offset=` | `view` | Newest first, paged (`limit` 1–200) |
| `GET /change-requests/{id}` | `view` | One request with `base_body` (text at `base_version`) and `current_body` (text now) |

* `proposed_body` is required for `modify`, must differ from the current text, and must be absent for `deprecate`.
  `reason` is required (3–4,000 characters after trimming). Text with NUL characters is a `422`.
* "Resolves ISS-n" links: the `resolves` numbers plus every `Resolves|Fixes|Closes ISS-n` in the reason. Each must be
  an open issue of the same project (`400 unknown_issue`, `400 issue_not_open`).
* Errors: `409 base_version_moved` when `base_version` is no longer current (re-read the requirement and write the
  proposal against the new text), `409 requirement_closed` for a rejected or deprecated requirement,
  `409 not_in_baseline` when deprecating a requirement that is not Approved or Implemented, `409 project_in_setup`
  while the project is in Setup, `400 proposed_body_required`, `400 no_change`, `400 unexpected_body`.
* `draft: true` keeps the request out of review and off the map until its proposer opens it.
* `source_suggestion_id` *(US-45, Sprint 5)*: the accepted AI suggestion the proposal was pre-filled from. It is kept
  on the request (and returned) and the finding's open auto issue is added to the resolved issues, so the merge
  closes it. Errors: `400 unknown_suggestion` (not in this project), `409 suggestion_unusable` (replaced or not
  ready), `400 suggestion_mismatch` (no option targets this requirement), `409 not_accepted` (the proposer has not
  accepted it). A `proposed_body` that still holds `[TBD — confirm]` is `400 tbd_unfilled`.

**Review and merge** *(US-35, FR-65, FR-98)*:

| Method & path | Permission | Purpose |
|---|---|---|
| `PATCH /change-requests/{id}` | `rcr.open`, proposer only | `{proposed_body?, reason?, rebase?, open?}`: a new proposal revision (earlier approvals are dismissed), write it against the current version, or open a draft. An unfilled `[TBD — confirm]` returns 400 `tbd_unfilled` |
| `GET /change-requests/{id}/reviews` | `view` | `{requests, reviews}`: who was asked and why, every review with its inline comments, `dismissed` when given on an earlier revision or base |
| `POST /change-requests/{id}/reviews` | `rcr.review` | `{decision: approve\|request_changes\|comment, proposal_revision, base_version, rationale?, comments?}`; `request_changes` needs a rationale, and a proposer cannot approve their own request (403). A changed proposal or base returns 409 `review_revision_changed`. |
| `POST /change-requests/{id}/reviewers` | `rcr.open`; the proposer, or a holder of `rcr.merge` | `{reviewer_id}`: ask another member |
| `GET /change-requests/{id}/agreement` | `view` | `{mergeable, unmet: [{code, message}]}`: the merge box |
| `POST /change-requests/{id}/merge` | `rcr.merge` | `{accepted_risk_reason?}`; `409 merge_blocked` with the unmet conditions in `details`; `409 target_retired` when the requirement was deprecated or rejected since |
| `POST /change-requests/{id}/close` | `rcr.merge` | `{reason}`: closed without merging |
| `POST /change-requests/{id}/withdraw` | proposer only | Withdrawn by its author |

**Version history** *(US-12)*: `GET /requirements/{id}/versions` (`view`) — every version, newest first:
`version_no`, `body`, `changed_by`, `changed_at` and the change request it was merged from (`{id, key}`, null for the
first version). Reading a protected requirement's history is audited (`viewed_protected`).
* Events: `change_request.opened` with ids, number, status and revision only, never the text. Opening a non-draft
  request also adds a sentence to the map (`graph.delta`). Reading a request about a protected requirement writes a
  `viewed_protected` audit row (NFR-13).

## 1. Endpoint Summary (10 planned)

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:8f67aa88621d1682ffbdb5966c9d769636f6081fe07d3551f00af7d25d5050e7 -->

| # | Method & Path | Purpose | FR trace |
|---|---|---|---|
| 1 | `POST /auth/login` | Authenticate, issue JWT | FR-37 |
| 2 | `POST /projects/{p}/documents` | Upload an SRS document (implemented — see section 0) | FR-01, FR-02 |
| 3 | `GET /documents/{id}` | Get document status/progress | US-03 |
| 4 | `GET /projects/{p}/requirements` | List requirements (implemented — see section 0) | FR-04, US-04 |
| 5 | `PATCH /requirements/{id}` | Correct extraction/segmentation, or edit text (triggers impact analysis) | FR-06, FR-24 |
| 6 | `GET /projects/{p}/findings`, `GET /findings/{id}` | List or read classified findings (implemented — US-07) | FR-13, FR-14, FR-27 |
| 7 | `PATCH /findings/{id}` | Confirm / dismiss / merge / reclassify a finding | FR-18, FR-20 |
| 8 | `GET /findings/{id}/clarification` | Read the stored question and answer; requires `view`; 200 or 404 if absent | FR-22, FR-23 |
| 8a | `POST /findings/{id}/clarification` | Queue generation or retry posted-question delivery/card refresh; requires `finding.review`; 202 accepted, 409 ineligible/already asked, 503 queue unavailable | FR-22 |
| 8b | `POST /clarifications/{id}/answer` | Answer a question; requires `req.comment`; 200 answered, 409 already answered, 422 invalid resolution | FR-23 |
| 9 | `GET /requirements/{id}/impact` | Get change-impact analysis for a requirement | FR-24, FR-25 |
| 10 | `GET /workspaces/{id}/dashboard` | Aggregated counts + graph data | FR-27, FR-29 |


<!-- /coderabbit-ai-generated:v1 -->
## 2. Selected Endpoint Detail

### `POST /projects/{p}/documents`  *(implemented — US-01)*

Uploads an SRS document into a project and enqueues extraction (FR-01, FR-02). Allowed while the project is in
`setup` (the initial SRS is uploaded then).

```
Request:  multipart/form-data
            file               PDF (.pdf) or Word (.docx); max MAX_UPLOAD_SIZE_MB, default 25
            import_mode        "proposals" (default) | "baseline"
            stakeholder_group  optional, ≤ 120 chars; copied onto the document's requirements
Response 202  + Location: /api/v1/documents/{document_id}
{
  "document_id": "uuid",
  "project_id": "uuid",
  "status": "queued",                        // queued | processing | done | failed
  "filename": "srs_v3.docx",
  "format": "docx",
  "size_bytes": 36686,
  "progress_percent": 0,
  "error_message": null,
  "requirement_count": 0,
  "import_mode": "proposals",
  "stakeholder_group": null,
  "uploaded_by": "uuid",
  "uploaded_at": "2026-10-01T04:40:38Z",
  "duplicate_of": null                       // id of an earlier identical upload in this project, else null
}
```

**Import mode** decides the requirements' state: `baseline` → **Approved** (needs `baseline.manage`: Owner, Admin,
Project Manager, Business Analyst); `proposals` → **Proposed** (needs `doc.upload`, which also covers Developer,
QA Engineer and Stakeholder). `duplicate_of` is informational: a re-upload is still accepted and processed.

**Errors** (body `{"error": {"code", "message", "request_id"}}` — `message` is written to be shown to the user):

| Status | `code` | When |
|---|---|---|
| 400 | `unsupported_file_type` | extension is not `.pdf` / `.docx` (legacy `.doc`, `.txt`, ReqIF get a specific hint) |
| 400 | `empty_file` | zero bytes |
| 400 | `corrupted_file` | content is not the claimed format, or a PDF/DOCX is truncated/unreadable |
| 400 | `file_content_mismatch` | e.g. a Word file renamed `.pdf`, or a password-protected Office file |
| 400 | `unsafe_file` | a `.docx` that expands to an unreasonable size (zip bomb) |
| 403 | `forbidden` | the role lacks `doc.upload` (Viewer, Compliance Reviewer), or lacks `baseline.manage` for a baseline import |
| 404 | `not_found` | the project does not exist or the caller is not a member of its workspace |
| 413 | `payload_too_large` | larger than the limit — refused **before** the body is read when the client declares its size, and cut off mid-stream when it doesn't |
| 422 | `validation_error` | no `file` part, or an unknown `import_mode` |
| 503 | `queue_unavailable` | the job queue is down; nothing was stored — retry |

Validation looks at the file's **content** (magic bytes, PDF end marker, DOCX structure), never at the
client's `Content-Type`. The client filename is sanitised and is used for display only; stored files are
named by document id.

### `GET /projects/{p}/documents`  *(implemented — US-03)*

Lists the project's documents, newest first. Query: `status` (filter), `limit` (1–100, default 20), `offset`.
Response: `{ "items": [<document>], "total", "limit", "offset" }`, where `<document>` has the same fields as
the upload response. Needs `view`.

### `GET /documents/{id}`  *(implemented — US-03)*

Returns one document. Poll this for status: `queued` → `processing` (`progress_percent` 10) → `done` (100)
or `failed`. A failed document carries a readable `error_message` prefixed with the stage that failed:
`[storage]`, `[extraction]` or `[persistence]`. A document in a workspace the caller does not belong to is a
**404**, not a 403. Needs `view`.

### `GET /projects/{p}/requirements`  *(implemented — US-04)*

Lists the project's requirements; within a document in source order. Query: `q` (case-insensitive search over
text and printed ID, max 200 chars), `state` (Proposed, Under_Review, Approved, Rejected, Implemented,
Deprecated), `origin` (document, post, change_request), `owner` (user id), `document_id`, `limit` (1–200,
default 50), `offset`. Response: `{ "items": [...], "total", "limit", "offset" }`, each item:

```
{ "requirement_id", "project_id", "document_id",
  "source_req_id" /* null when the document printed none */,
  "body" /* verbatim */, "location", "order_index", "stakeholder_group", "is_protected", "current_version",
  "state", "origin", "owner_id" /* null = unassigned */, "owner_name" }
```

**Dashboard filters on the lists (FR-28, code review B16).** This list and `…/findings`, `…/change-requests` and
`…/issues` also accept the dashboard's requirement filters — `req_type`, `group`, `owner`, `state` (requirement
state), `priority` — applied with the same queries as `GET /projects/{p}/analytics`, so a dashboard number and the
list it opens hold the same rows. Findings also take `include_dismissed=true` (the dashboard counts dismissed
findings); change requests take `open=true` (open, needs update, approved) and `risk=low|medium|high|unknown` (their
latest consequence report); issues take `auto=true`.

An empty list is a normal response: check the document's `status` / `error_message` to explain it. The "issue
badges" of the US-04 card arrive with the issues tables (Sprint 4).

### `GET /projects/{p}/findings` and `GET /findings/{id}`  *(implemented — US-07)*

Both need `view`; a non-member gets 404. The list is paginated (`limit` ≤ 200, `offset`) and filters on
`category`, `status`, `requirement` (findings about one requirement) and `low_confidence`. Stale findings
(a requirement changed since) are left out. Every finding is AI output (`source: "AI"`, NFR-17).

```
Response 200 (list):
{
  "items": [
    {
      "id": "uuid", "project_id": "uuid", "source": "AI",
      "category": "Conflicting", "status": "flagged", "severity": null,
      "confidence": 0.87, "confidence_percent": 87, "low_confidence": false,
      "explanation": "REQ-014 requires a reply within 2 s; REQ-041 allows 10 s.",
      "evidence_spans": [{"requirement_id": "uuid", "label": "REQ-014", "quote": "within 2 seconds", "start": 31, "end": 47}],
      "requirements": [{"id": "uuid", "label": "REQ-014", "body": "...", "state": "approved", "is_protected": false, ...}],
      "dependency_direction": null, "vague_terms": [], "missing_information": [],
      "context_version": 3, "prompt_version": "v2", "analysis_run_id": "uuid", "created_at": "..."
    }
  ],
  "total": 1, "limit": 50, "offset": 0
}
```

### `PATCH /findings/{id}`

Human review action on a flagged finding (FR-18). The original AI output is retained, never overwritten (FR-20).

```
Request:
{ "action": "dismiss" | "confirm" | "merge" | "reclassify",
  "reclassify_to": "Duplicate"   // only if action = reclassify
}
Response 200: updated finding, with original_ai_output preserved
Response 403: finding involves a protected requirement and the caller lacks
              `protected.signoff` (DR-05)
```

### Change request edits and merges  *(implemented — US-33, FR-98)*

Editing a request (`PATCH /change-requests/{id}`) refuses an unfilled `[TBD — confirm]` with 400 `tbd_unfilled`, as
creation does; merging checks it again (B12). `POST /change-requests/{id}/merge` answers 409 `target_retired` when the
requirement was deprecated or rejected in the meantime, and such requests stay `needs_update` (B05).

## 3. Deferred (Post-MVP) API Surface

US-20 calls for a documented, versioned, public REST API for third-party consumers with configurable per-consumer rate limits (FR-40). This is explicitly deferred beyond the semester MVP — the 10 endpoints above are for the product's own frontend only, not a public integration surface.

## 4. Error Handling Convention

- All endpoints return a consistent `{ "error": { "code", "message", "request_id" } }` body on failure (`details` is added on 422). `request_id` matches the `X-Request-ID` response header — quote it when reporting a problem.
- LLM classification failures retry up to 3x with exponential backoff (NFR-07) before the finding is marked failed rather than silently dropped.
- Validation errors (Pydantic) return 422 with per-field detail.
- Responses over 1 KiB are gzip-compressed when the client sends `Accept-Encoding: gzip`.
- `GET /projects/{p}/graph` is built once per `graph_revision` and served from Redis to every viewer (ADR-32).
- Any request body other than a document upload is capped at 2 MiB: `413 payload_too_large`.
- Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`
  and a `Content-Security-Policy` that allows nothing (the API never serves pages; `/docs` is exempt in development).
  `/api/*` responses are `Cache-Control: no-store` unless the route sets its own policy. Staging and production add
  `Strict-Transport-Security`.

## Appendix A — Every Implemented Operation

Generated on 3 Dec 2026 from the FastAPI OpenAPI schema of `main` at `782fad8` (`app.openapi()`; 189 operations), so it lists
exactly what the code serves. Grouped by tag. Permissions per route are in each route module's docstring and
in [`docs/contracts/permissions.md`](../contracts/permissions.md). The WebSocket gateway is `/ws`
(`app/realtime/gateway.py`, authenticates in its first frame); it is not in the OpenAPI schema.

| Tag | Method | Path | Summary |
|---|---|---|---|
| ai-feedback | `GET` | `/api/v1/projects/{project_id}/ai-feedback` | AI feedback: dismissals by category and pattern, and suggestion outcomes |
| ai-feedback | `PUT` | `/api/v1/projects/{project_id}/ai-feedback/threshold` | How many dismissals of one pattern surface it for tuning |
| analysis | `GET` | `/api/v1/analysis-runs/{analysis_run_id}` | One analysis run with its findings (the result card's data) |
| analytics | `GET` | `/api/v1/projects/{project_id}/analytics` | The project's quality dashboard counts |
| analytics | `GET` | `/api/v1/workspaces/{workspace_id}/analytics` | Every project's headline numbers |
| auth | `POST` | `/api/v1/auth/login` | Authenticate and receive a JWT |
| auth | `POST` | `/api/v1/auth/logout` | End this browser's session (revokes the refresh cookie) |
| auth | `GET` | `/api/v1/auth/me` | Return the authenticated user and their workspaces |
| auth | `POST` | `/api/v1/auth/refresh` | Trade the refresh cookie for a new access token (silent re-login) |
| auth | `POST` | `/api/v1/auth/signup` | Create an account with a join code |
| auth | `POST` | `/api/v1/auth/register` | Open sign-up, step 1: e-mail a verification link (ADR-37) |
| auth | `POST` | `/api/v1/auth/register/verify` | Open sign-up, step 2: verify the e-mail and create the account and workspace |
| auth | `GET` | `/api/v1/auth/signup-options` | Which ways to create an account this server offers |
| baselines | `GET` | `/api/v1/baselines/{baseline_id}` | One baseline and the requirements it froze |
| baselines | `GET` | `/api/v1/baselines/{baseline_id}/compare/{other_baseline_id}` | What changed from one baseline to another |
| baselines | `GET` | `/api/v1/projects/{project_id}/baselines` | The project's baselines |
| baselines | `POST` | `/api/v1/projects/{project_id}/baselines` | Freeze a labelled snapshot of the agreed baseline |
| change requests | `GET` | `/api/v1/change-requests/{change_request_id}` | One change request |
| change requests | `PATCH` | `/api/v1/change-requests/{change_request_id}` | Edit the proposal (proposer): a new revision, earlier reviews dismissed |
| change requests | `GET` | `/api/v1/change-requests/{change_request_id}/agreement` | Whether it can be merged now, and every unmet condition (FR-98) |
| change requests | `GET` | `/api/v1/change-requests/{change_request_id}/checks` | The change request's consequence report: checks, findings delta, risk |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/checks/rerun` | Run the change request's checks again (queued) |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/close` | Close without merging (rejected), with a reason |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/merge` | Merge: version n+1 in one transaction, or 409 with the unmet conditions |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/reviewers` | Ask one more person to review (the proposer, or a member who may merge) |
| change requests | `GET` | `/api/v1/change-requests/{change_request_id}/reviews` | Who was asked to review, and every review (dismissed ones marked) |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/reviews` | Approve, request changes or comment (with inline comments) |
| change requests | `POST` | `/api/v1/change-requests/{change_request_id}/withdraw` | Withdraw your own change request |
| change requests | `GET` | `/api/v1/projects/{project_id}/change-requests` | The project's change requests, newest first |
| change requests | `POST` | `/api/v1/requirements/{requirement_id}/change-requests` | Propose a change to a requirement (RCR-n) |
| change requests | `GET` | `/api/v1/requirements/{requirement_id}/impact` | What a change to this requirement would touch (no LLM) |
| changes | `GET` | `/api/v1/change-requests/{change_request_id}/graph-preview` | What merging this change request would do to the map (the Preview layer) |
| changes | `GET` | `/api/v1/projects/{project_id}/changes` | The written change log beside the map, newest first |
| changes | `PUT` | `/api/v1/projects/{project_id}/changes/seen` | Mark the change log read up to now (for 'since my last visit') |
| changes | `GET` | `/api/v1/projects/{project_id}/changes/summary` | What changed since a date, a baseline or my last visit |
| changes | `POST` | `/api/v1/projects/{project_id}/changes/summary` | Summarise changes since… with an optional AI paragraph (labelled AI) |
| changes | `GET` | `/api/v1/projects/{project_id}/graph/revisions` | The time slider: baseline revisions and labelled baselines, oldest first |
| changes | `GET` | `/api/v1/projects/{project_id}/graph/revisions/{graph_snapshot_id}` | The map as it was at one point of the time slider (read-only) |
| channels | `GET` | `/api/v1/channels/{channel_id}` | Get a channel |
| channels | `PATCH` | `/api/v1/channels/{channel_id}` | Rename a channel or change its topic |
| channels | `POST` | `/api/v1/channels/{channel_id}/archive` | Archive a channel: read-only and hidden by default |
| channels | `GET` | `/api/v1/channels/{channel_id}/members` | The people listed on a private channel |
| channels | `POST` | `/api/v1/channels/{channel_id}/members` | List a workspace member on a private channel |
| channels | `DELETE` | `/api/v1/channels/{channel_id}/members/{user_id}` | Take someone off a private channel |
| channels | `POST` | `/api/v1/channels/{channel_id}/read` | Mark the channel as read by the caller (clears its unread count) |
| channels | `GET` | `/api/v1/projects/{project_id}/channels` | The project's channels the caller can see, with unread counts |
| channels | `POST` | `/api/v1/projects/{project_id}/channels` | Create a channel (public, or private with a member list) |
| clarifications | `POST` | `/api/v1/clarifications/{clarification_id}/answer` | Mark a clarification question answered with the resolution (FR-23) |
| clarifications | `GET` | `/api/v1/findings/{finding_id}/clarification` | The finding's clarification question and its answer |
| clarifications | `POST` | `/api/v1/findings/{finding_id}/clarification` | Generate the finding's clarification question now (queued) |
| compliance | `GET` | `/api/v1/projects/{project_id}/compliance/audit` | The audit trail of protected requirements (JSON, or CSV with format=csv) |
| compliance | `GET` | `/api/v1/projects/{project_id}/compliance/queue` | What waits for a compliance reviewer, and every protected requirement |
| compliance | `POST` | `/api/v1/projects/{project_id}/protection` | Protect many requirements at once, e.g. right after an import |
| compliance | `PUT` | `/api/v1/requirements/{requirement_id}/protection` | Mark a requirement protected (compliance-critical), or remove it with a reason |
| composer | `POST` | `/api/v1/channels/{channel_id}/requirement-posts` | Post a requirement in a channel: a card plus a Proposed requirement |
| composer | `GET` | `/api/v1/composer/templates` | The EARS sentence templates, their slots and examples |
| composer | `GET` | `/api/v1/lint/catalogue` | The lint catalogue the composer runs in the browser |
| composer | `GET` | `/api/v1/me/drafts` | Your drafts, newest first |
| composer | `POST` | `/api/v1/me/drafts` | Start a draft |
| composer | `DELETE` | `/api/v1/me/drafts/{draft_id}` | Delete Draft |
| composer | `GET` | `/api/v1/me/drafts/{draft_id}` | Get Draft |
| composer | `PATCH` | `/api/v1/me/drafts/{draft_id}` | Autosave: replace the draft's fields |
| composer | `POST` | `/api/v1/projects/{project_id}/improve-wording` | Suggest an EARS rewrite (AI, shown as a diff, never applied here) |
| composer | `POST` | `/api/v1/projects/{project_id}/lint` | Lint a draft on the server (no AI, nothing stored) |
| composer | `POST` | `/api/v1/projects/{project_id}/preflight` | Dry-run analysis of a draft: likely findings, nothing stored |
| composer | `POST` | `/api/v1/projects/{project_id}/requirements` | Propose a requirement from the composer (posted as a card, analysed live) |
| composer | `POST` | `/api/v1/projects/{project_id}/similar` | Requirements similar to a draft (embedding only, nothing stored) |
| decision rules | `GET` | `/api/v1/change-requests/{change_request_id}/decision` | Who decides this change request |
| decision rules | `DELETE` | `/api/v1/decision-rules/{decision_rule_id}` | Remove a decision rule (not the default) |
| decision rules | `PATCH` | `/api/v1/decision-rules/{decision_rule_id}` | Edit a decision rule (open items pick it up at their next update) |
| decision rules | `GET` | `/api/v1/findings/{finding_id}/decision` | Who decides this finding |
| decision rules | `GET` | `/api/v1/issues/{issue_id}/decision` | Who decides this issue |
| decision rules | `GET` | `/api/v1/projects/{project_id}/decision-rules` | The project's decision rules |
| decision rules | `POST` | `/api/v1/projects/{project_id}/decision-rules` | Add a decision rule |
| discussion | `DELETE` | `/api/v1/change-requests/{change_request_id}/vote` | Withdraw my vote on a change request |
| discussion | `PUT` | `/api/v1/change-requests/{change_request_id}/vote` | Support or oppose a change request (display only) |
| discussion | `GET` | `/api/v1/change-requests/{change_request_id}/votes` | Support and opposition on a change request |
| discussion | `DELETE` | `/api/v1/change-requests/{change_request_id}/watch` | Stop watching a change request |
| discussion | `GET` | `/api/v1/change-requests/{change_request_id}/watch` | Am I watching this change request? |
| discussion | `PUT` | `/api/v1/change-requests/{change_request_id}/watch` | Watch a change request |
| discussion | `DELETE` | `/api/v1/issues/{issue_id}/watch` | Stop watching an issue |
| discussion | `GET` | `/api/v1/issues/{issue_id}/watch` | Am I watching this issue? |
| discussion | `PUT` | `/api/v1/issues/{issue_id}/watch` | Watch an issue |
| discussion | `GET` | `/api/v1/requirements/{requirement_id}/comments` | The requirement's discussion, oldest first |
| discussion | `POST` | `/api/v1/requirements/{requirement_id}/comments` | Comment on a requirement |
| discussion | `GET` | `/api/v1/requirements/{requirement_id}/links` | Links a person made from or to this requirement |
| discussion | `POST` | `/api/v1/requirements/{requirement_id}/links` | Assert depends on / refines / related to |
| discussion | `DELETE` | `/api/v1/requirements/{requirement_id}/links/{link_id}` | Remove a link (people only; nothing automatic ever does, DR-19) |
| discussion | `GET` | `/api/v1/requirements/{requirement_id}/social` | Discussion summary for the requirement drawer |
| discussion | `DELETE` | `/api/v1/requirements/{requirement_id}/vote` | Withdraw my vote on a requirement |
| discussion | `PUT` | `/api/v1/requirements/{requirement_id}/vote` | Support or oppose a requirement (display only) |
| discussion | `GET` | `/api/v1/requirements/{requirement_id}/votes` | Support and opposition on a requirement |
| discussion | `DELETE` | `/api/v1/requirements/{requirement_id}/watch` | Stop watching a requirement |
| discussion | `GET` | `/api/v1/requirements/{requirement_id}/watch` | Am I watching this requirement? |
| discussion | `PUT` | `/api/v1/requirements/{requirement_id}/watch` | Watch a requirement |
| documents | `DELETE` | `/api/v1/documents/{document_id}` | Remove an uploaded SRS from the project (its requirements and baselines stay) |
| documents | `GET` | `/api/v1/documents/{document_id}` | Get a document's processing status and progress |
| documents | `GET` | `/api/v1/projects/{project_id}/documents` | List the project's documents |
| documents | `POST` | `/api/v1/projects/{project_id}/documents` | Upload an SRS document into a project and queue it for extraction |
| exports | `GET` | `/api/v1/baselines/{baseline_id}/export` | Template SRS of a labelled baseline (DOCX, PDF or Markdown) |
| exports | `GET` | `/api/v1/baselines/{baseline_id}/open-items` | Open-items report beside a labelled baseline (Markdown, PDF or JSON) |
| exports | `GET` | `/api/v1/projects/{project_id}/export` | Template SRS of the current baseline (DOCX, PDF or Markdown) |
| exports | `GET` | `/api/v1/projects/{project_id}/open-items` | Open-items report beside the current baseline (Markdown, PDF or JSON) |
| findings | `GET` | `/api/v1/findings/{finding_id}` | One finding |
| findings | `POST` | `/api/v1/findings/{finding_id}/review` | Confirm, dismiss, merge, reclassify, reopen or escalate a finding (US-10) |
| findings | `GET` | `/api/v1/findings/{finding_id}/reviews` | Every human decision on a finding, oldest first |
| findings | `PATCH` | `/api/v1/findings/{finding_id}/severity` | Override a finding's severity with a reason (the proposal is kept) |
| findings | `POST` | `/api/v1/projects/{project_id}/concerns` | Raise a concern: a finding by a person, with an issue to discuss it |
| findings | `GET` | `/api/v1/projects/{project_id}/findings` | The project's findings with confidence, explanation and the requirements involved |
| health | `GET` | `/health` | Liveness |
| health | `GET` | `/health/ready` | Readiness |
| issues | `GET` | `/api/v1/issues/{issue_id}` | One issue |
| issues | `PATCH` | `/api/v1/issues/{issue_id}` | Edit, label, assign, close or reopen an issue |
| issues | `GET` | `/api/v1/issues/{issue_id}/comments` | An issue's comments, oldest first |
| issues | `POST` | `/api/v1/issues/{issue_id}/comments` | Comment on an issue |
| issues | `GET` | `/api/v1/projects/{project_id}/issues` | The project's issues, newest first |
| issues | `POST` | `/api/v1/projects/{project_id}/issues` | Open an issue about requirements of the project |
| join codes | `POST` | `/api/v1/join` | Join a workspace (or project) with a code, as a signed-in user |
| join codes | `DELETE` | `/api/v1/join-codes/{join_code_id}` | Revoke a join code |
| join codes | `GET` | `/api/v1/workspaces/{workspace_id}/join-codes` | List the workspace's join codes with uses and expiry |
| join codes | `POST` | `/api/v1/workspaces/{workspace_id}/join-codes` | Create a join code (the full code is returned only now) |
| join codes | `GET` | `/api/v1/workspaces/{workspace_id}/join-requests` | Join requests waiting for a decision (or all, with ?status=) |
| join codes | `GET` | `/api/v1/workspaces/{workspace_id}/join-requests/{join_request_id}/decision` | A join request and its decision so far |
| join codes | `POST` | `/api/v1/workspaces/{workspace_id}/join-requests/{join_request_id}/decision` | Approve (choosing the role) or deny a join request |
| map | `GET` | `/api/v1/projects/{project_id}/graph` | The requirements map: requirements as nodes, findings as edges |
| map | `PUT` | `/api/v1/projects/{project_id}/graph/positions` | Save node positions (the shared layout) |
| me | `GET` | `/api/v1/me/permissions` | The caller's effective permissions in a project or workspace |
| messages | `GET` | `/api/v1/channels/{channel_id}/messages` | Channel history, newest page first (cursor pagination) |
| messages | `POST` | `/api/v1/channels/{channel_id}/messages` | Post a message, or reply in a thread with parent_id |
| messages | `DELETE` | `/api/v1/messages/{message_id}` | Delete your own chat message (its replies stay) |
| messages | `GET` | `/api/v1/messages/{message_id}` | One message (clients re-read it after a message.* event) |
| messages | `PATCH` | `/api/v1/messages/{message_id}` | Edit your own chat message (shown as edited) |
| messages | `GET` | `/api/v1/messages/{message_id}/thread` | A thread: its first message, then a page of replies, oldest first |
| notifications | `GET` | `/api/v1/notifications` | My inbox |
| notifications | `GET` | `/api/v1/notifications/counts` | Unread counts per group |
| notifications | `POST` | `/api/v1/notifications/read` | Mark notifications as read |
| project context | `GET` | `/api/v1/projects/{project_id}/context` | The project brief, its field states and what Setup still needs |
| project context | `PUT` | `/api/v1/projects/{project_id}/context` | Edit or confirm brief fields (activates the project when all required are confirmed) |
| project context | `POST` | `/api/v1/projects/{project_id}/context/draft` | Draft the brief fields nobody has confirmed from one of the project's documents |
| project context | `GET` | `/api/v1/projects/{project_id}/context/versions` | Version history of the project brief, newest first |
| projects | `GET` | `/api/v1/projects/{project_id}` | Get a project |
| projects | `PATCH` | `/api/v1/projects/{project_id}` | Edit a project's name, description or settings |
| projects | `GET` | `/api/v1/projects/{project_id}/members` | The project team, with any project-level roles |
| projects | `PUT` | `/api/v1/projects/{project_id}/members/{user_id}` | Add a workspace member to the team, optionally with a project-level role |
| projects | `GET` | `/api/v1/workspaces/{workspace_id}/projects` | List the workspace's projects |
| projects | `POST` | `/api/v1/workspaces/{workspace_id}/projects` | Create a project (starts in Setup) |
| requirements | `POST` | `/api/v1/ownership-requests/{ownership_request_id}/decision` | Accept or decline an ownership request (US-36) |
| requirements | `GET` | `/api/v1/projects/{project_id}/requirements` | List a project's requirements |
| requirements | `GET` | `/api/v1/requirements/{requirement_id}` | One requirement with its allowed moves and approval readiness |
| requirements | `PATCH` | `/api/v1/requirements/{requirement_id}` | Move a requirement through its lifecycle (US-37) |
| requirements | `GET` | `/api/v1/requirements/{requirement_id}/ownership-requests` | A requirement's ownership requests, oldest first (US-36) |
| requirements | `POST` | `/api/v1/requirements/{requirement_id}/ownership-requests` | Ask to own a requirement (US-36) |
| requirements | `POST` | `/api/v1/requirements/{requirement_id}/signoff` | Sign off the current text of a protected requirement (FR-21) |
| requirements | `GET` | `/api/v1/requirements/{requirement_id}/versions` | Every version of the requirement, newest first (US-12) |
| roles | `GET` | `/api/v1/permissions` | The permission catalogue, grouped for the role editor |
| roles | `DELETE` | `/api/v1/roles/{role_id}` | Delete a custom role nobody holds any more |
| roles | `PATCH` | `/api/v1/roles/{role_id}` | Rename a custom role or change its permissions |
| roles | `GET` | `/api/v1/workspaces/{workspace_id}/roles` | The roles this workspace can assign: the nine defaults and its custom roles |
| roles | `POST` | `/api/v1/workspaces/{workspace_id}/roles` | Create a custom role from catalogue permissions |
| settings | `POST` | `/api/v1/projects/{project_id}/reanalyse` | Analyse the project again with its current thresholds (no re-upload) |
| settings | `GET` | `/api/v1/projects/{project_id}/thresholds/preview` | What candidate thresholds would select, before saving them |
| srs | `GET` | `/api/v1/projects/{project_id}/srs` | The project's SRS drafts and published versions, newest first |
| srs | `POST` | `/api/v1/projects/{project_id}/srs` | Start an updated SRS draft (sections are written in the background) |
| srs | `GET` | `/api/v1/projects/{project_id}/srs/readiness` | The readiness checklist before generating an updated SRS |
| srs | `GET` | `/api/v1/srs/{srs_id}` | One updated SRS with its sections |
| srs | `GET` | `/api/v1/srs/{srs_id}/compare/{other_srs_id}` | Compare two SRS versions section by section and requirement by requirement |
| srs | `POST` | `/api/v1/srs/{srs_id}/discard` | Discard a draft |
| srs | `GET` | `/api/v1/srs/{srs_id}/export` | Download the SRS as Markdown, DOCX or PDF |
| srs | `POST` | `/api/v1/srs/{srs_id}/fidelity` | Check that every baseline requirement appears once, verbatim, and nothing else |
| srs | `GET` | `/api/v1/srs/{srs_id}/open-items` | The open-items report beside this SRS (Markdown, PDF or JSON) |
| srs | `POST` | `/api/v1/srs/{srs_id}/publish` | Publish the draft as the next immutable SRS version |
| srs | `PATCH` | `/api/v1/srs/{srs_id}/sections/{key}` | Accept, edit or regenerate one section (requirement sections are locked) |
| suggestions | `GET` | `/api/v1/findings/{finding_id}/suggestions` | The AI's suggested resolutions for a finding |
| suggestions | `POST` | `/api/v1/findings/{finding_id}/suggestions/regenerate` | Ask for new options that respect an instruction |
| suggestions | `GET` | `/api/v1/projects/{project_id}/suggestions/stats` | How people responded to the AI's suggestions (NFR-36) |
| suggestions | `POST` | `/api/v1/suggestions/{suggestion_id}/feedback` | Record a response to a suggestion (append-only) |
| suggestions | `POST` | `/api/v1/suggestions/{suggestion_id}/rating` | Rate an option's correctness (analysts, the CP2 study) |
| timeline | `GET` | `/api/v1/requirements/{requirement_id}/timeline` | Everything that happened to a requirement |
| workspaces | `GET` | `/api/v1/workspaces` | The workspaces the caller belongs to, with their role in each |
| workspaces | `POST` | `/api/v1/workspaces` | Create a workspace (you become its Owner) |
| workspaces | `GET` | `/api/v1/workspaces/{workspace_id}` | Get a workspace |
| workspaces | `PATCH` | `/api/v1/workspaces/{workspace_id}` | Rename a workspace |
| workspaces | `POST` | `/api/v1/workspaces/{workspace_id}/leave` | Leave the workspace (the last Owner must transfer ownership first) |
| workspaces | `GET` | `/api/v1/workspaces/{workspace_id}/members` | The workspace's active members and their roles |
| ai-usage | `GET` | `/api/v1/projects/{project_id}/llm-usage` | AI calls used and left this month, estimated tokens, `exhausted` flag |
| ai-usage | `GET` | `/api/v1/projects/{project_id}/llm-usage/log` | Latest AI calls (`baseline.manage`) |
| ai-usage | `GET` | `/api/v1/workspaces/{workspace_id}/llm-usage` | AI usage totals across the workspace's projects |
| workspaces | `GET` | `/api/v1/workspaces/{workspace_id}/members/{user_id}/permissions` | A member's role permissions and the grants and revokes on top of them |
| workspaces | `PUT` | `/api/v1/workspaces/{workspace_id}/members/{user_id}/permissions` | Give or take away specific permissions for one member (applies on their next request) |
| workspaces | `DELETE` | `/api/v1/workspaces/{workspace_id}/members/{user_id}` | Remove a member: access ends at once and their sockets close |
| workspaces | `PATCH` | `/api/v1/workspaces/{workspace_id}/members/{user_id}` | Change a member's workspace role (applies on their next request) |
| workspaces | `GET` | `/api/v1/workspaces/{workspace_id}/needs-reassignment` | Items still owned by former members (SX-11) |
