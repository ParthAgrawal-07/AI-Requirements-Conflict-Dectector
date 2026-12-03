# Architecture Decision Records

**ADR-01 to ADR-37 — pre-filter, taxonomy, tenancy, real-time, trust layer, context, updated SRS, hybrid candidates, AI providers, embeddings, one-vs-many classification, hybrid candidates built and the hand-off check for Dependent, and open sign-up**

| | |
|---|---|
| **ADR-01–ADR-07** | Accepted during planning (below, in full) |
| **ADR-08–ADR-13** | Made during Sprint 0–1 implementation; detail in `system-design.md` §11 |
| **ADR-14–ADR-29** | Proposed by the Step 7 scope extension, revisions 1–5 ([`IT314_RCD_Scope_Extension_v5.md` §9](../planning/v5/IT314_RCD_Scope_Extension_v5.md#9-proposed-architecture-decisions-adr-14-to-adr-29)); each is confirmed by its owner in the sprint that builds it |

---

## ADR-01: Embedding Pre-Filter Before LLM Classification

**Status:** Accepted

**Context:** Cross-checking every requirement pair for conflicts is an O(n²) problem. A ~200-requirement SRS has ~20,000 candidate pairs; running every pair through an LLM is slow and expensive.

**Decision:** Generate a Sentence-Transformers embedding per requirement, store it in pgvector, and only send pairs above a configurable similarity threshold to the LLM classifier.

**Consequences**
- Expected to cut LLM calls by 70%+ versus brute-force all-pairs comparison (NFR-05).
- Encoded as a domain rule too (DR-10): similarity is a filter, not itself proof of conflict or duplication — a true conflict can exist between dissimilar-sounding requirements, which this pre-filter may miss. **Revision 4** answers that gap with rule-based cross-checks that run regardless of similarity (ADR-27, FR-101) and with recall measured below the threshold (NFR-37).
- The similarity threshold must be tunable without a code change (FR-10, US-06) since an over-tight threshold silently drops true conflicts.

## ADR-02: 5-Category Issue Taxonomy (Adding "Incomplete")

**Status:** Accepted

**Context:** Ten independent team drafts of the requirements were merged. Three drafts used a 4-category taxonomy (Conflicting, Duplicate, Ambiguous, Dependent); one draft plus the official project brief text explicitly included a 5th category, Incomplete.

**Decision:** 5 categories were adopted as authoritative: Conflicting, Duplicate, Ambiguous, Incomplete, Dependent.

**Consequences**
- DR-01 was corrected to the five categories in the Step 6 conflict review (CR-01); the canonical numbering is now `requirements-spec.md` (CR-21).
- Conflicting, Duplicate and Dependent are pair-based; Ambiguous and Incomplete are assessed per requirement (CR-02, FR-11).
- Classification stories that some drafts split into 3–4 separate stories were merged into a single epic (US-05) to match how the pipeline actually executes.

## ADR-03: PostgreSQL + pgvector Over a Dedicated Vector DB

**Status:** Accepted

**Context:** Vector similarity search is needed for the embedding pre-filter, but the system also needs standard relational data (documents, requirements, findings, audit logs) with strong consistency guarantees.

**Decision:** Use PostgreSQL with the pgvector extension rather than a separate dedicated vector database (e.g., Pinecone, Weaviate).

**Consequences**
- One database to operate, back up, and reason about transactionally — simpler for a small, one-semester team.
- pgvector indexing (IVFFlat/HNSW) is less specialized than a purpose-built vector DB; acceptable at the semester's expected data scale.

## ADR-04: Async Job Queue (Celery + Redis) for the Analysis Pipeline

**Status:** Accepted

**Context:** Full-document analysis (extraction → embedding → classification) can take minutes for a large SRS and must not block the upload request.

**Decision:** Run the pipeline as a Celery task backed by Redis; the API returns immediately with a document ID and status, and the frontend polls/subscribes for progress (US-03).

**Update (Step 7, SX-07):** clients no longer rely on polling alone — events are pushed over WebSocket (ADR-15), with polling kept as the fallback.

**Consequences**
- Meets NFR-01 (target completion time) and NFR-04 (concurrent job support) without a synchronous request timing out.
- Adds operational complexity (a worker process, a broker) that Sprint 0 must account for in the Docker Compose setup.

## ADR-05: Precision/Recall/F1 Over an Arbitrary Agreement Target

**Status:** Accepted

**Context:** An early draft proposed an "80% agreement" accuracy target for classification, which is not a standard, benchmarkable metric in a classification system.

**Decision:** Standardize on precision, recall, and F1 per category, validated against a labeled benchmark set (NFR-21, NFR-22).

**Consequences**
- Requires building a labeled benchmark set of requirement pairs before the Week 7 checkpoint — see `test-plan.md`.
- Makes the false-positive/false-negative trade-off explicit and tunable per category rather than hidden in a single aggregate number.

## ADR-06: Human-in-the-Loop by Domain Rule, Not Just UX Choice

**Status:** Accepted

**Context:** An AI classification system that silently edits or removes requirements is a serious risk in a requirements-engineering context — false positives compound if left unchecked, and compliance-critical text must never be altered without sign-off.

**Decision:** Encode "no silent delete/merge/alter" and "protected requirements require manual review" as domain requirements (DR-04, DR-05), not merely as default UI behavior that could later be bypassed.

**Consequences**
- Every resolution path (confirm/dismiss/merge/reclassify, US-10) requires an explicit human action, logged for audit (FR-19, NFR-13).
- AI-generated content must remain visually distinguishable from human-approved content (NFR-17) — a frontend requirement, not just a backend one.

## ADR-07: JWT-Only Auth for MVP; SSO Deferred

**Status:** Accepted

**Context:** FR-37 allows for "the organization's existing SSO/LDAP where applicable," but implementing real SSO federation is a significant, deployment-specific effort not required to demonstrate the core value proposition.

**Decision:** Ship JWT-based authentication only for the semester MVP (US-19); leave the SSO/LDAP integration point named in the requirement but unimplemented.

**Consequences**
- Keeps auth scope inside one sprint (Sprint 1 in the rev. 5 plan) rather than expanding into an enterprise-identity integration project.
- **Step 7 (SX-02):** an account can be created only with a valid join code or invite link; the CLI only creates the first platform admin.
- US-20 (REST API) and US-21 (Jira/Confluence/GitHub) remain deferred for the same reason — they depend on a more complete auth/integration story than JWT-only supports.

---

## ADR-08 to ADR-13: Implementation Decisions (Sprint 0–1)

Recorded in `system-design.md` §11; summarised here so the log is complete.

| # | Decision | Why |
|---|---|---|
| ADR-08 | Modular monolith with one image run as API and worker | Fits team size and timeline; module boundaries keep a later split cheap |
| ADR-09 | Services own transactions; routes are thin; `get_db` never commits | A failed request cannot leave partial writes; business rules live in one testable layer |
| ADR-10 | Enums as `VARCHAR` + `CHECK` | The taxonomy may evolve; `CHECK`s migrate cleanly, native enums do not |
| ADR-11 | Two-phase file storage, storage keys not paths, a body-size guard before parsing | No orphan files, no traversal, and no gigabyte writes before a size check |
| ADR-12 | Cross-workspace access returns 404 | Does not reveal that another tenant's row exists |
| ADR-13 | Worker tasks are idempotent and claim-based | Required by `acks_late`; makes duplicate delivery and crash recovery safe |

## ADR-14 to ADR-29: Extended-Scope Decisions (Step 7, proposed)

| # | Decision | Why | Consequence | Status |
|---|---|---|---|---|
| **ADR-14** | Tenancy: Workspace → Project → Channel, with a **Membership** table | Multi-workspace membership | Sprint 0 migration | Workspace → Project and `memberships` implemented in `0004`; channels ⬜ |
| **ADR-15** | Real-time: WebSocket in the API process, fan-out via **Redis pub/sub**, REST the only write path | One validated write path | No sticky sessions | Proposed |
| **ADR-16** | **Incremental analysis runs** per new or changed requirement | Live feedback at bounded cost | `analysis_runs` table | Proposed |
| **ADR-17** | Requirements change **only through change requests**; risk level is **rule-based** | Trust, DR-04 | Risk rules tested by a case table | Proposed |
| **ADR-18** | Notifications are rows plus a WebSocket push | No mail service needed | Email deferred | Proposed |
| **ADR-19** | Chat detection is **opt-in per project** | Privacy, cost | Off by default | Proposed |
| **ADR-20** | **Permission-based RBAC**: code checks permissions; roles are named permission sets, seeded with 9 defaults; project-level role override | "Many roles" without code changes | `roles`, `role_permissions` tables; tests iterate the permission catalogue | Implemented in `0004` (`roles`, `role_permissions`, `require_permission`) |
| **ADR-21** | **Graph deltas**: the server derives `graph.delta` events (nodes and edges added, changed, removed) from committed data; the client keeps a graph store; node positions are persisted per project so the layout stays stable | Live map without re-analysis or a jumping layout | Graph API `GET /projects/{p}/graph?revision=` plus delta events | Proposed |
| **ADR-22** | **GitHub-style collaboration objects**: Issue and Change Request (with base version, reviews, checks, merge) are first-class entities | Familiar workflow; clean two-owner handling | `issues`, `change_requests.base_version`, `reviews`, `review_comments` | Proposed |
| **ADR-23** | **EARS templates and a deterministic lint** in the composer; the LLM is used only for pre-flight and wording suggestions | Better requirements at the source; no cost per keystroke | Pattern catalogue shared by the lint and DR-07 | Proposed |
| **ADR-24** | **Suggestions as a separate asynchronous step** after a finding is stored, with a `suggestions` and `suggestion_feedback` store; prompts include up to 5 recent accepted or edited examples from the same project; **change sentences are templated from graph deltas**, and only the optional summary paragraph uses the LLM | Findings never wait for suggestions; feedback improves results without fine-tuning; written changes are exact and free | Two tables and a `SuggestionService`; NFR-36 measured | Proposed |
| **ADR-25** | **One finding model, three sources**: `findings.source` = ai, rule or person; one review workflow, one issue model | Human concerns and rule hits are first-class; AI misses become measurable | `source`, `raised_by`, `external_ref`, `rule_id` columns | Proposed |
| **ADR-26** | **Decision rules engine**: rules per project keyed on category, label, group, type, protected; most specific wins; the merge transaction checks the decision owner's approval on the current proposal revision | Explicit authority; no voting; no stale approvals | `decision_rules` table; `proposal_revision` on change requests and reviews | Proposed |
| **ADR-27** | **Rule-based cross-checks outside the similarity filter** on extracted attributes (entity, metric, value, unit, comparison, actor, condition, negation, modality), indexed by entity and metric | Catches differently worded conflicts deterministically and cheaply | `requirement_attributes` table; one rule module per check | Proposed |
| **ADR-28** | **Versioned project context and a context-pack builder** shared by every LLM call: `project_contexts` (one row per version) and `ContextPackBuilder` that selects brief summary, actors, matched glossary terms and top-3 SRS sections by embedding similarity under a token cap | Correct classification needs the product's context; one builder keeps prompts consistent and cost bounded | `project_contexts` table, `projects.status`, `context_version` on findings and suggestions | Partly implemented: `projects.status` (`0004`), `project_contexts`, `document_sections`, `findings.context_version` (`0011`); `ContextPackBuilder` ⬜ |
| **ADR-29** | **Updated SRS as a stored, sectioned document**: `srs_documents` and `srs_sections`; requirement sections are rendered by the system from baseline items, narrative sections by the LLM one call per section; a `FidelityChecker` gates publishing | Keeps the LLM away from requirement text; section review and regeneration are cheap | Migration `0012_srs_documents`; export reads the published version | Proposed |

| **ADR-30** | **Hybrid candidate generation**: a pair becomes an LLM candidate when any of six signals fires — embedding neighbours (top-*k* or above threshold), shared rare terms, quantity clash, opposed concepts (lexicon), bounded vs unbounded, opposite modality — ranked and capped per requirement and per run; rule-signal pairs are never cut by the per-requirement cap; facts from the rule signals reach the prompt as "pre-check notes"; a minimal attribute extractor moves from S5 to S2 to feed this | The embedding filter caps system recall: a reworded conflict below the threshold is never classified (REQ-028/024, REQ-036/037, REQ-038/039 in the planted SRS). Recall first at the candidate step; precision from the classifier and people | `candidate_pairs.signals jsonb` and `classification_status` incl. `disputed` (migration `0006`); `concepts.yaml` lexicon; candidate-recall report from Sprint 2 with a 100 % gate on the planted conflicts. Full plan: [`conflict-detection-strategy.md`](conflict-detection-strategy.md) | Proposed (24 Oct 2026) |
| **ADR-31** | **AI providers**: Google Gemini API as the LLM, Groq API as the backup used only when Gemini is unavailable (rate limit, 5xx, timeout — never on a refusal or invalid output); embeddings with **BAAI/bge-small-en-v1.5** run locally | Team decision; a second provider keeps analysis running during outages and free-tier limits; local embeddings cost nothing per call | `GeminiTransport`, `GroqTransport`, `FallbackTransport` behind `LLMClient`; provider and model recorded on every AI result; same 384-dim vector column (no migration), re-embedding by `model_version`, similarity threshold re-tuned. Supersedes "Anthropic or OpenAI" and "all-MiniLM-L6-v2" in earlier documents. Details and open questions: [`ai-providers.md`](ai-providers.md) | Accepted (24 Oct 2026); code change in Sprint 2 |
| **ADR-32** | **Map snapshot cached per revision**: `GET /projects/{p}/graph` stores the serialised, gzip-compressed snapshot in Redis under `(project, include_dismissed, graph_revision)` for 15 minutes; one request per revision builds it behind a short Redis lock while the others wait (up to 5 s) for it; the API also gzips any response over 1 KiB | CP2 found 50 viewers opening the 500-node map at once waited up to 16 s (NFR-02: 2 s): every viewer rebuilt the same ~640 KiB snapshot. Keying on the revision is safe because every map-visible write commits and then bumps `graph_revision` (ADR-21), the invariant the `?revision=` 304 already relies on. Alternatives: an in-process cache (one build per worker, memory per worker, no shared lock) and an `ETag` alone (helps only clients that already hold the map) | `app/graph/snapshot_cache.py`; Redis down → built per request as before. Measured at 500 nodes / 2,250 edges, 2 workers, 50 viewers: opening together p95 5.06 s → 0.46 s, reconnect storm p95 4.31 s → 0.50 s, 653 KB → 137 KB per snapshot. A write that changes the map **must** go through `deltas.publish`, or viewers keep the old snapshot until the next bump | Proposed (7 Nov 2026) |
| **ADR-33** | **Embeddings stay on `all-MiniLM-L6-v2`; new projects start at a 0.70 similarity threshold.** Amends ADR-31's embedding clause (Gemini and Groq unchanged). `SIMILARITY_THRESHOLD_DEFAULT` sets a new project's threshold; existing projects keep theirs | Measured on benchmark v2 (`eval/reports/s6_embedding_threshold.md`): at the same number of LLM pair calls bge-small-en-v1.5 is equal or slightly worse than MiniLM (document ~85 pairs: 0.75 vs 0.85 recall; AUC 0.71 vs 0.71 and 0.91 vs 0.95), and switching re-embeds every vector. At 0.75 the pre-filter passed only 50% / 49% of labelled issue pairs; 0.70, tuned on the dev split, passes 70% / 65% | ~40% more pair calls per analysis; migration `0012b` changes only the column default; `eval/threshold_sweep.py` re-runs the comparison (`--embedder bge` stays in the benchmark). Revisit with a larger labelled set or a fine-tuned model (open decision below) | Proposed (7 Nov 2026) |
| **ADR-34** | **One-vs-many pair classification; new projects start at a 0.60 similarity threshold.** Candidate pairs that share a requirement are classified in one LLM call (`Classifier.classify_against`, prompt `group_v1`, at most `LLM_PAIR_GROUP_SIZE` = 10 pairs a call, planned by `app/classification/grouping.py`): document runs, posted requirements, pre-flight and change-request probes. Amends ADR-33's threshold (0.70 → 0.60) | Free tiers limit requests (Gemini 2.5 Flash: 20 a day; Groq: 8,000 tokens a minute, 200,000 a day), and one call per pair made a post up to 11 calls. Benchmark v2, Groq `gpt-oss-120b`, context pack on (`eval/reports/one_vs_many.md`): at 0.60 the 149 candidate pairs took **50 calls** (+3 re-asks) instead of 149; on the 73 pairs a 0.70 threshold sends, macro F1 **0.862** against 0.823 for one call per pair (Conflicting 0.97 both, Duplicate 0.889 vs 0.929, Dependent 0.727 vs 0.571). The 76 pairs 0.60 adds found every remaining planted conflict (19/19) plus 2 duplicates and 2 dependencies, for 1 false conflict and 5 false Dependents | A post costs one pair call plus the wording check; each verdict is validated on its own and only the missing ones are re-asked; a group of one keeps the measured pair prompt. Findings record `prompt_version = group-v1` and `focus_requirement`; directions are stored in the pair's order. Migration `0012c` changes only the column default (existing projects keep theirs). `LLM_PAIR_GROUP_SIZE=1` restores one call per pair. Watch Dependent precision on low-similarity pairs; the labelled set is small | Proposed (9 Nov 2026) |
| **ADR-35** | **Hybrid candidates built; guide-aligned pair prompts; Dependent needs similarity.** Builds ADR-30's S1, S2 and S4: a pair is a candidate when it is similar (top-*k* at or above the threshold, unchanged), among a requirement's `CANDIDATE_NEAREST_FLOOR` (4) nearest neighbours whatever the similarity, among its `CANDIDATE_LEXICAL_TOP` (3) neighbours by IDF-weighted shared terms (≥ 2, generic synonyms folded), or states an opposed concept about a shared term (`app/embeddings/lexical.py`). Pair prompt v6 / group prompt v3: the labelling guide's coverage test, a decision order, Dependent in three forms only, examples from an unrelated domain. A Dependent verdict is stored only when the pair's similarity reaches the project's threshold (`gate_dependent`) | Similarity alone passed 45 of 57 labelled issue pairs at 0.60; a pair never sent is never found (US-05: recall first). Benchmark v2, Groq `gpt-oss-120b` (`eval/reports/accuracy_hybrid.md`): 56 of 57 reach the classifier; end to end, recall over all five categories and both splits rose from 0.79 to 0.89, Conflicting recall to 1.00 on dev and held-out; strict precision fell from 0.81 to 0.75, much of it on unlabelled pairs the guide supports (listed for adjudication). Dependent verdicts on pairs only the new signals reach were wrong 7 times in 7. The v1 Conflicting section's examples were benchmark sentences (leakage); v6 replaces them | 149 → 372 candidate pairs, 50 → 83 one-vs-many calls on the benchmark; each signal has a setting (0 / false switches it off) and `Signals`/`SIMILARITY_ONLY` for callers. The US-06 preview still counts the similarity signal only. No migration (no `signals` column yet). Findings record `prompt_version = v6` / `group-v3`; single checks stay on v3 (v4 measured, lower Incomplete recall). Not at 95% precision: Dependent is near 0.5 and the labels need adjudicating for the wider net | Proposed (22 Nov 2026) |
| **ADR-36** | **Hand-off signal and check for Dependent.** A rule (`app/embeddings/handoff.py`) matches what one requirement *establishes* (stores or records a value, makes one configurable, puts something into a state, provides a capability, sends or generates a message or report, retains for a period) against what another *presupposes* (a condition clause, a state participle, a definite report it extends, a message that needs an address, "its retention period"). It is (1) a candidate signal (`CANDIDATE_HANDOFF`) and (2) the trigger for a directed **hand-off check** (`LLM_HANDOFF_VERIFIER`, prompt `handoff_v1`): when the stored verdict of such a pair is None after `gate_dependent`, one call asks whether A uses what B establishes; a confirmed answer (confidence ≥ 0.70) is stored as Dependent, consumer on producer | Dependent was the weakest category (P/R 0.50/0.50 on dev). The misses were not caused by the similarity gate: the classifier answered None — and every labelled dependency it called None fired the hand-off (`eval/reports/handoff.md`). NLI cross-encoders give no signal for Dependent (`nli_cross_encoder.md` §6) | Benchmark v2, Groq `gpt-oss-120b`, end to end and strict: Dependent dev 5/10 → 9/10 found, precision 0.50 → 0.60; held-out 3/4 → 4/4, precision 0.43 → 0.40. The signal fires on 30 pairs (11 labelled dependencies) and adds 9 candidates, among them REQ-008/REQ-027 that no other signal reached; the check cost 22 calls on top of ~83. Findings from the check record `prompt_version = handoff-v1`, `first_verdict = None` and the hint; the check never fails a pair (an error leaves None). Rules were written from the dev dependencies, so held-out is not a clean test of them. Eval scripts replay the 22 Nov recordings with `--candidates hybrid-adr35` (the candidate set without hand-off) | Proposed (23 Nov 2026) |
| **ADR-37** | **Optional open sign-up with e-mail verification, for public deployments.** With `OPEN_SIGNUP_ENABLED=true`, `POST /auth/register` stores a *pending registration* (Argon2 password hash, SHA-256 of a single-use token) and e-mails a link; `POST /auth/register/verify` turns the token into an account plus a **new workspace that account owns** (Owner role, audited `workspace_created`) in one transaction. `GET /auth/signup-options` tells the SPA to show "Create account". Mail goes out over SMTP (`SMTP_*` settings, standard library only) and is the only mail the product sends. Off by default. Amends SX-02 / FR-37 (invite-only) for deployments that switch it on, and ADR-18 ("no mail service") for this one purpose | A public site serving many organisations needs a way for a new organisation's first person to get in without the operator setting each one up by hand. Verifying first means an address its owner never confirmed never becomes an account, and someone using another person's address cannot block them (each attempt is its own pending row). Alternatives: organisation invite links from the platform admin (keeps SX-02, still manual); creating the account unverified and gating sign-in (an attacker's row would hold the owner's address) | `/register` always answers `202 verification_sent`; an address that already has an account gets a "sign in instead" e-mail rather than a link, and both paths pay one Argon2 hash, so the route reveals nothing about which addresses are registered. Mail is sent after the response. Self-registered users never join an existing workspace and are never platform admins, so tenant isolation (ADR-12) and SX-14 are unchanged. Staging/production refuse to start with open sign-up and no `SMTP_HOST` or a non-https `APP_BASE_URL`; development without SMTP logs the message. The link page needs a click, so mail scanners that open links do not use up the token. Migration `0013b` (`pending_registrations`). Both sign-up routes share `SIGNUP_ATTEMPTS_PER_MINUTE` | Proposed (20 Nov 2026) |
| **ADR-38** | **NLI cross-encoder orders the pairs to classify (ranking only).** Builds `nli_cross_encoder.md` §7.1, first half. With `NLI_MODEL` set (a Hugging Face id or a local folder of the fine-tuned `nli-req-deberta-v2`; published as `Parth2904/nli-req-deberta-v2`, public, epoch 1), the worker scores each pending pair of a run in both directions (`app/embeddings/nli.py`): contradiction = mean P(contradiction), entailment = the smaller P(entailment). The pairs are ordered by reciprocal-rank fusion (k = 60) of contradiction, entailment and cosine similarity; the order is stored as `analysis_work_items.priority`, and dispatch sends pairs, and one-vs-many groups by their best-ranked pair, in that order, also on resume. Scores are kept on `candidate_pairs` (`nli_contradiction`, `nli_entailment`, `nli_model`). Unset, nothing changes | Classification spends a monthly LLM budget (NFR-28); when it runs out mid-run, the pairs left are parked. Today they are dispatched in id order, which is random. Ranking only matters then: with budget for every pair, the findings are the same in any order. NLI ranks conflicts far better than similarity (held-out average precision 0.81 vs 0.38) but is not a filter: about half its flags are not conflicts, and it gives no signal for Dependent (§6). One model, not the two of the report's best fusion: v2's own mutual entailment ranks duplicates as well as the zero-shot model's | `eval/reports/nli_budget_sim.md`, replayed group-v3 verdicts, no LLM call; order "v2 + v2 duplicate + similarity (app, ADR-38)". At 25% of the pairs: dev Conflicting 12/15 found (similarity order 10/15), Duplicate 11/14 (9/14), Dependent 4/10 (5/10); held-out Conflicting 9/10 (8/10), Duplicate 4/4 (4/4), Dependent 1/4 (2/4). At 100%: identical to every other order. So it trades a little Dependent recall under a tight budget for Conflicting and Duplicate. v2's training data contains no benchmark sentence (`nli_cross_encoder.md` §3), but ten requirement IDs appear in both splits' labels, so held-out is not a fully clean test of a trained model (§7.5). Cost: a ~370 MB download (epoch 1, fp16) and an estimated 1 GB more worker memory (not measured); CPU scoring of the 372 benchmark candidates took about a minute in the experiment, and it runs before the first classification call. In production the download is kept in the `models` volume (`docker-compose.prod.yml`), so a deploy does not repeat it. A scoring failure logs the exception type (no requirement text) and keeps the old order. Never drops a pair, never decides a category (ADR-30 §2, DR-10, ADR-06). Migration `0015`. Needs sign-off from the owners of `embeddings/` and `classification/` | Proposed (2 Dec 2026) |

**Risk-level rule (ADR-17, tune at CP2):** **High** if any new High-severity Conflicting finding, a protected requirement affected, or more than 10 requirements affected; **Medium** if any Medium-severity finding or 3 to 10 affected; **Low** otherwise.

---

## Open Decision: Advanced ML/DL Depth

Not yet an ADR because the team has not committed to it. The current architecture (embedding pre-filter + LLM classification) is solid engineering but light on "real" ML/DL — a general AI agent could largely approximate this by uploading documents directly to an LLM.

Recommended next step (pending team decision, gap D6): fine-tune a domain-specific Sentence-Transformer embedding model on labeled requirement pairs. This upgrades the embeddings owner's (Heet's) scope rather than adding a new role. It is listed as extension 6 in [`IT314_RCD_Scope_Extension_v5.md` §12](../planning/v5/IT314_RCD_Scope_Extension_v5.md#12-extensions-after-this-semester). The structured-slot extractor once listed as a stretch goal is now in scope as the attribute extraction behind rule-based cross-checks (US-58, ADR-27).

**Explicitly advised against for this semester:** a GNN for impact prediction (insufficient labeled data), fine-tuning a custom LLM from scratch, RLHF, and multimodal support — all flagged as scope-creep risks for a 14-week timeline.
