> Converted from the final-submission document `5_07_System_Testing.docx` (IT314 Group 5, 2 Dec 2026); its diagrams are the Mermaid sources in the appendix. Figures are measured on the commits each document names; for results on the current `main` see [docs/testing/README.md](../testing/README.md).

IT314 Software Engineering · Group 5

# **AI Requirements Conflict Detector**

**System Testing**

Black-box test cases (equivalence partitioning, boundary values, decision tables, state transitions) and acceptance-level test cases

| **Field** | **Value** |
|---|---|
| Document | 07 — System Testing |
| Project | AI Requirements Conflict Detector (RCD) — IT314, Autumn 2026–27 |
| Group | 5 · 10 members |
| Code baseline | GitHub `main` at commit `57d7906` (29 Nov 2026) + documentation update of 30 Nov 2026; evidence measured 30 Nov – 2 Dec 2026 |
| Date | 2 Dec 2026 |
| Sources | Product Backlog v5 acceptance criteria; backend/tests, frontend/tests and e2e/ on main @ 57d7906 (29 Nov 2026); evidence/backend_test_coverage.txt; evidence/ci_runs_main.txt |

## 1. Scope and Approach

System testing treats RCD as a black box through its public interfaces, the REST API and the browser UI, against the requirements in document 01. Two kinds of cases are listed:

- **Black-box cases (BB-nn)** are derived with equivalence partitioning, boundary-value analysis, decision tables, state-transition testing and error guessing. They run against the real FastAPI application with PostgreSQL + pgvector and Redis. Only the LLM is a scripted fake.
- **Acceptance cases (AT-nn)** come from the acceptance criteria of the user stories in the Product Backlog v5. The two protected demo paths and the CP2 loop are automated end-to-end with Playwright in a real browser.
| **Field** | **Meaning** |
|---|---|
| ID | Unique case id |
| Story | User story / requirement it traces to |
| Preconditions | State before the steps |
| Steps / input | What the tester (or test) does and the input data |
| Expected | Observable result that decides pass or fail |
| Automated test | `file::function` that executes the case (backend paths relative to `backend/`) |
| Status | Result on `main` at `57d7906`: **Pass** = the automated test passed in the 30 Nov 2026 evidence run (3,759 passed, 0 failed) or the E2E workflow is green on `main` (`evidence/ci_runs_main.txt`, #130, 29 Nov 2026) |

**Environment.** Backend tests run in the backend Docker image against PostgreSQL 16 + pgvector and Redis 7, as in CI. E2E tests use Playwright (`e2e/playwright.config.ts`) against the Compose stack started in the E2E workflow.

## 2. Black-Box Test Cases

### 2.1 Upload (US-01) — equivalence classes and boundaries of the uploaded file

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-01 | US-01 | Member with `doc.upload`; project exists | Upload a valid PDF in proposals mode | 202 Accepted with document id, status `queued` | tests/api/test_documents_upload.py::test_pdf_returns_202_with_document_id_and_queued_status | Pass |
| BB-02 | US-01 | Same | Upload a valid DOCX | 202 Accepted | …::test_docx_is_accepted | Pass |
| BB-03 | US-01 | Same | Upload a `.exe` renamed to `.pdf` (invalid class: wrong content) | 400 with a specific code; nothing stored (FR-02, CR-16) | `…::test_returns_400_with_a_specific_code_and_stores_nothing` (parametrised over bad types) | Pass |
| BB-04 | US-01 | Size limit = 25 MB (default) | Upload a file of exactly the limit (boundary) | Accepted | …::test_exactly_at_the_limit_is_accepted | Pass |
| BB-05 | US-01 | Same | Upload a file of limit + 1 byte (boundary + 1) | 413 `payload_too_large`; nothing kept on disk or in DB | `…::test_one_byte_over_the_limit_is_413_and_nothing_is_kept`; `test_body_limit.py::test_huge_upload_is_refused_up_front_and_nothing_touches_the_database_or_disk` | Pass |
| BB-06 | US-01 | Member **without** `baseline.manage` | Upload with `import_mode=baseline` | 403; the same member may upload as proposals | …::test_roles_without_baseline_manage_cannot_import_a_baseline_but_can_propose | Pass |
| BB-07 | US-01 | Member of workspace A | Upload into a project of workspace B | 404; nothing stored (ADR-12) | …::test_another_workspaces_project_is_404_and_nothing_is_stored | Pass |
| BB-08 | US-01 | Broker (Redis) unavailable | Upload a valid PDF | 503 `queue_unavailable`; no orphan row or file | …::test_queue_outage_returns_503_and_leaves_no_orphan | Pass |
| BB-09 | US-01 | — | Upload with an unknown `import_mode` value | 422 | …::test_unknown_import_mode_is_422 | Pass |

### 2.2 Extraction (US-02)

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-10 | US-02 | DOCX/PDF with printed IDs `REQ-014`, `REQ-001-A` | Process the document | IDs kept verbatim; text kept verbatim (DR-03) | `tests/ingestion/test_segmenter.py::test_extracts_correct_ids`, `test_multi_part_prefixes_are_kept_whole`, `test_wording_is_preserved_verbatim` | Pass |
| BB-11 | US-02 | Document with a table of contents and page numbers | Process | TOC lines and page numbers excluded, not taken as requirements | `test_toc_lines_excluded`; `test_pdf_parser.py::test_repeated_header_and_page_numbers_removed` | Pass |
| BB-12 | US-02 | Several shall sentences under one ID; duplicate IDs; weak modal | Process | Kept and marked `needs_review` with reasons, never dropped | `test_several_shall_sentences_under_one_id_flagged`, `test_duplicate_ids_flagged`, `test_weak_modal_flagged` | Pass |
| BB-13 | US-02 | Corrupted or encrypted PDF / corrupted DOCX | Parse | Parse error; document `failed` | `test_pdf_parser.py::test_corrupted_pdf_raises_parse_error`, `test_encrypted_pdf_raises_parse_error`; `test_docx_parser.py::test_corrupted_docx_raises_parse_error` | Pass |
| BB-14 | US-02 | Standard names in text | "REQ-014", "AES-256" | Standard names are never taken as requirement IDs; cross-references are not the requirement's own ID | `test_segmenter.py::test_standard_and_encoding_names_are_not_ids`; `test_cross_reference_is_not_treated_as_own_id` | Pass |

### 2.3 Sign-up, join codes and sessions (US-19, US-25, US-27)

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-15 | US-19 | Valid join code | Sign up with name, e-mail, password ≥ 12 chars and the code | Account + membership with the code's role; signed in | tests/api/test_signup.py::test_creates_the_account_and_the_membership_and_signs_the_user_in | Pass |
| BB-16 | US-19 | — | Sign up with a bad code / an existing e-mail / a weak password | One identical generic refusal; nothing created (NFR-35) | `test_a_bad_code_creates_nothing`, `test_an_existing_email_gets_the_same_answer_as_an_invalid_code`, `test_the_refusal_names_neither_the_code_nor_the_email_as_the_reason` | Pass |
| BB-17 | US-19 | Rate limit 5/min per address | Six sign-up attempts in one minute from one address (boundary) | Attempts 1–5 answered; 6th is 429 | test_the_sixth_attempt_per_minute_from_one_address_is_429 | Pass |
| BB-18 | US-25 | Signed-in user | `POST /join` with an expired, used-up or revoked code | One identical generic answer | tests/security/test_join_codes.py::test_expiry_use_limit_and_revocation_give_one_identical_answer | Pass |
| BB-19 | US-25 | Limit 10 per 600 s (code default) | 11 guesses from one address | Cut off after 10; a valid code after the limit is still refused | `test_guessing_with_post_join_is_cut_off_after_ten_attempts`, `test_a_valid_code_after_the_limit_is_still_refused` | Pass |
| BB-20 | US-25 | Code with `max_uses` = 1 | Two people redeem at the same time | Exactly one gets in | test_two_people_racing_for_the_last_use_only_one_gets_in | Pass |
| BB-21 | US-25 | Owner | Create a join code granting Owner or Admin | Refused (SX-14) | tests/api/test_join_codes.py::test_owner_and_admin_codes_are_refused | Pass |
| BB-22 | US-19 | Signed in | Log in with a wrong password vs an unknown e-mail | Identical 401 answers | tests/api/test_auth.py::test_wrong_password_and_unknown_email_look_identical | Pass |
| BB-23 | US-19 | Valid refresh cookie | Re-use a refresh token after the grace window | Whole session revoked; 401 | tests/api/test_auth_refresh.py::test_a_replayed_token_revokes_the_whole_session | Pass |
| BB-24 | NFR-35 | — | Eleven wrong `POST /auth/login` attempts for one e-mail | 429 after the limit | `tests/api/test_auth.py::TestLoginRateLimit::test_a_correct_password_past_the_e_mail_limit_is_refused`, `::test_one_address_spraying_many_accounts_is_limited`, `::test_other_accounts_are_unaffected_by_one_accounts_limit` (PR #125) | Pass |

### 2.4 Permissions and tenant isolation (US-27, NFR-11)

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-25 | US-27 | 9 default roles | Call every permission-guarded route with every default role (decision table) | Allowed exactly when the role holds the route's permission | tests/permissions/test_matrix.py::test_route_is_allowed_exactly_for_holders_of_its_permission | Pass |
| BB-26 | US-27 | — | Inspect every route for an access declaration | No route without one | tests/api/test_access_invariants.py | Pass |
| BB-27 | NFR-11 | Member of workspace A | Read a finding / requirement / channel of workspace B | 404, never 403 | `test_findings.py::test_another_workspaces_finding_is_a_404`; `test_lifecycle.py::test_another_workspaces_requirement_is_a_404`; `test_channels.py::test_another_workspaces_channel_is_a_404` | Pass |
| BB-28 | NFR-27 | Member with an open socket | Owner removes the member | Socket closed; next request 404 | `test_members.py::test_the_removed_members_socket_closes`; `tests/realtime/test_gateway.py::test_revoking_the_membership_closes_the_socket` | Pass |
| BB-29 | US-49 | PM | Create a custom role with a permission the PM does not hold | Refused | test_roles.py::test_no_one_grants_what_they_do_not_hold | Pass |

### 2.5 Context gate and detection (US-60, US-05, US-06, US-07, US-58)

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-30 | US-60 | Project in `setup` | Start analysis | 409 `project_in_setup` naming the missing fields | `tests/services/test_projects_gate.py::test_the_gate_error_renders_as_a_409_with_its_own_code`, `test_the_message_names_what_the_manager_still_has_to_do` | Pass |
| BB-31 | US-60 | Manager | Confirm the last required brief field | Project becomes `active` | tests/api/test_context.py::test_a_manager_confirms_the_brief_and_the_project_becomes_active | Pass |
| BB-32 | US-05 | Two requirements with different limits for the same measure ("2 s" vs "10 s") | Run rule checks | Conflicting finding, source **Rule** | tests/search/test_rule_checker.py::test_different_limits_for_the_same_measure | Pass |
| BB-33 | US-58 | Rule finding exists | LLM disagrees | The AI never removes a rule finding | test_rule_checker.py::test_the_ai_never_removes_a_rule_finding | Pass |
| BB-34 | US-05 | Fake LLM returns invalid JSON 3 times | Classify a pair | Asked again up to 3 times, then the pair is `failed`, not dropped | `tests/classification/test_detection.py::test_invalid_output_is_asked_again_up_to_three_times`, `test_a_pair_that_never_validates_is_recorded_as_failed_not_dropped` | Pass |
| BB-35 | US-05 | Gemini unavailable | Classify | Falls back to Groq; a refusal does not switch | `tests/classification/test_llm_client.py::test_fallback_transport_switches_to_backup_on_unavailable`, `test_fallback_transport_does_not_switch_on_refusal` | Pass |
| BB-36 | NFR-28 | Monthly budget = N | N + 1 LLM calls | Calls counted up to N; the run parks and resumes when budget returns | `tests/classification/test_budget_guard.py::test_calls_are_counted_until_the_allowance_and_never_beyond`; `tests/services/test_requirement_runs.py::test_an_exhausted_budget_parks_the_run_once_and_it_resumes_when_budget_returns` | Pass |
| BB-37 | US-06 | Vague requirement ("fast") | Single check | Ambiguous, vague word named and highlighted | test_detection.py::test_ambiguous_names_and_highlights_the_vague_word | Pass |
| BB-38 | US-07 | Finding below the confidence threshold | Open findings | Marked low confidence | tests/api/test_findings.py::test_below_the_threshold_it_is_marked_low_confidence | Pass |
| BB-39 | US-05 | Embedding threshold and top-k | Generate candidates | Only pairs above the threshold, at most k per requirement, stored once (a < b) | `tests/embeddings/test_candidates.py::test_the_threshold_and_k_limit_the_pairs`, `test_similar_requirements_become_one_canonical_pending_pair` | Pass |

### 2.6 Review, lifecycle and change requests (US-10, US-37, US-33–US-35)

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-40 | US-10 | Finding `dismissed` | Try `confirm` (illegal transition) | 409 `illegal_review` | tests/api/test_finding_review.py::test_illegal_reviews_and_stale_findings_are_a_409 | Pass |
| BB-41 | US-10 | Finding on a protected requirement | Analyst vs Compliance Reviewer acts | Only the Compliance Reviewer may act | test_only_a_compliance_reviewer_acts_on_a_protected_requirements_finding | Pass |
| BB-42 | US-37 | Requirement `Proposed` | Developer approves; author withdraws; reject without reason | 403; allowed; refused until a reason is given | `tests/api/test_lifecycle.py::test_a_developer_cannot_approve_but_can_mark_implemented`, `test_only_the_author_may_withdraw_a_proposal`, `test_a_rejection_needs_a_reason` | Pass |
| BB-43 | US-35 | Open change request | Proposer approves own request | Approval does not count (API and DB) | tests/api/test_review_merge.py::test_no_self_approval_in_the_api_or_the_database | Pass |
| BB-44 | US-35 | Approved request | Proposer edits the text, then merge is tried | Earlier approvals dismissed; merge 409 with every unmet condition | `test_editing_the_proposal_dismisses_earlier_approvals`, `test_merge_is_refused_with_every_unmet_condition` | Pass |
| BB-45 | US-35 | Two open requests on one requirement | Merge the first | The second must rebase (`needs_update`) | test_a_competing_request_must_rebase_before_it_can_merge | Pass |
| BB-46 | US-33 | Requirement moved past the base version | Open a request on the old base | Refused | tests/api/test_change_requests.py::test_a_moved_base_version_is_refused | Pass |

### 2.7 Messaging, map and other features

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| BB-47 | US-29 | Member | Post an empty message; an over-long message; a message containing HTML | Refused; refused; stored as plain text | `tests/api/test_messages.py::test_empty_and_overlong_messages_are_refused`, `test_html_is_stored_as_plain_text` | Pass |
| BB-48 | US-29 | Member | Post faster than the message rate limit | 429 | test_posting_is_rate_limited | Pass |
| BB-49 | US-14 | Client holds current revision | `GET /projects/{p}/graph` with that revision | 304 Not Modified | tests/api/test_graph.py::test_a_client_holding_the_current_revision_gets_304 | Pass |
| BB-50 | US-14 | Viewer | Save node positions | Refused (cannot rearrange the shared layout) | test_a_viewer_cannot_rearrange_the_shared_layout | Pass |
| BB-51 | US-40 | Two baselines | Compare v1.1 with v1.0 | Added / changed with diff / removed | tests/api/test_baselines.py::test_v1_1_compared_with_v1_0 | Pass |
| BB-52 | US-38 | Two users | Read or mark the other user's notifications | Refused | tests/api/test_notifications.py::test_one_cannot_read_or_mark_another_persons_notifications | Pass |
| BB-53 | US-53 | Member | Vote twice on one requirement | One vote per member; votes never change state | tests/api/test_social.py::test_one_vote_per_member_and_votes_never_change_state | Pass |

### 2.8 Boundary values used

| **Input** | **Boundary** | **Values tested** | **Cases** |
|---|---|---|---|
| Upload size | 25 MB default (`max_upload_size_mb`) | exactly the limit; limit + 1 byte | BB-04, BB-05 |
| Sign-up attempts | 5 per minute per address and per e-mail | 5th allowed, 6th refused | BB-17 |
| Join attempts | 10 per 600 s (code default) | 10th allowed, 11th refused | BB-19 |
| Join code uses | max_uses | last use raced by two people | BB-20 |
| Password length | 12–128 characters | weak password refused before the code is used (`test_a_weak_password_is_rejected_before_the_code_is_used`) | BB-16 |
| LLM output retries | 3 | 3 invalid replies → failed | BB-34 |
| LLM budget | monthly allowance N | N calls counted, N + 1 waits | BB-36 |
| Message length | maximum body length | empty and over-long refused | BB-47 |
| Risk thresholds | 3 and 10 affected requirements | 2/3/10/11 (unit level, document 06 §3.2) | — |

## 3. Acceptance Test Cases

| **ID** | **Story** | **Preconditions** | **Steps / input** | **Expected** | **Automated test** | **Status** |
|---|---|---|---|---|---|---|
| AT-01 | US-19, US-25, US-01, US-02 | Protected demo path A | PM creates a join code (UI) → developer signs up with it → switches to the project → uploads an SRS → sees `REQ-014` in the requirements table; the code shows 1 use | Every step succeeds in the browser; developer has no Baseline option | `e2e/join_upload.spec.ts` — "create code → join → upload → see requirements" | Pass (E2E workflow green on `main`, 24 Nov 2026) |
| AT-02 | US-19 (NFR-35) | A used-up or wrong code | Sign up with it | Alert "We could not create an account" | `e2e/join_upload.spec.ts` — "a used-up or wrong code is refused with one generic message" | Pass (E2E) |
| AT-03 | US-58, US-56, US-45, US-33, US-35, US-57, US-40 (CP2) | Demo data seeded; two owners | Rule conflict appears → issue auto-opened for both owners → three AI suggestions → both owners mark a preference → manager accepts an edited option → change request pre-filled, resolves ISS-n → decision owner reviews → merge → v1.1 vs v1.0 comparison | Issue labelled `conflict`, assigned to both; finding source `Rule`; 3 options; "Merged: … is now v2."; comparison "0 added · 1 changed · 0 removed · 1 unchanged" | e2e/cp2_full_loop.spec.ts | Pass (E2E) |
| AT-04 | smoke | Stack running | Call `/health`; open the app signed out | API healthy; redirected to Welcome back sign-in page | e2e/smoke.spec.ts | Pass (E2E) |
| AT-05 | US-24, US-60 | Platform admin | Create a workspace and project; confirm the brief | Project moves from `setup` to `active` | `test_projects.py::test_a_new_project_starts_in_setup_with_analysis_disabled`; `test_context.py::test_a_manager_confirms_the_brief_and_the_project_becomes_active` | Pass |
| AT-06 | US-60 | Processed initial SRS | Draft the brief with AI | Fields drafted and labelled until confirmed | test_context.py::test_a_manager_can_draft_the_brief_from_a_processed_document | Pass |
| AT-07 | US-26 | Owner | Change a member's role; remove a member | Applies on the next request; removed member loses access, content kept | `test_members.py::test_an_owner_changes_a_role_and_it_applies_on_the_next_request`, `test_removal_ends_access_keeps_content_and_is_announced` | Pass |
| AT-08 | US-28 | Analyst | Create a public channel, a private channel; a new project | Normalised name; private channel 404 for others; `#general` created | `test_channels.py::test_an_analyst_creates_a_public_channel_with_a_normalised_name`, `test_a_private_channel_is_a_404_for_people_not_listed`, `test_a_new_project_gets_general` | Pass |
| AT-09 | US-29 | Members in a channel | Reply in a thread; @mention | Thread counted; mention parsed to members who can see the channel; mentioned user notified | `test_messages.py::test_replies_form_a_thread_and_are_counted`, `test_mentions_are_parsed_to_members_who_can_see_the_channel`; `test_notifications.py::test_a_mention_notifies` | Pass |
| AT-10 | US-30 | Contributor | Propose a requirement with the composer | Card posted with a numbered requirement; analysis queued | test_composer.py::test_proposing_posts_a_card_with_a_numbered_requirement_and_queues_its_analysis | Pass |
| AT-11 | US-31 | Posted requirement | Live analysis completes | Compared with the baseline; card in the thread; clean card says analysis can miss conflicts | `test_requirement_runs.py::test_a_post_is_compared_with_the_baseline_and_the_run_closes_with_its_finding`; `test_result_card.py::test_a_clean_result_says_analysis_can_miss_conflicts_and_mentions_nobody` | Pass |
| AT-12 | US-14 | Map open | A run finishes | Map hears the delta | `test_requirement_runs.py::test_after_the_run_the_map_hears_about_it`; frontend `map.test.tsx` "adds the new node and edge from a delta and says so in the feed" | Pass |
| AT-13 | US-07 | Findings exist | Open a finding | Confidence, explanation, evidence and both requirements shown | test_findings.py::test_a_finding_shows_confidence_explanation_evidence_and_both_requirements | Pass |
| AT-14 | US-09 | Confirmed finding | Request a question; owner answers | Question queued; answer recorded in each requirement's history; finding resolved | `test_clarifications.py::test_a_question_can_be_requested_and_is_queued`, `test_answering_records_the_resolution_in_each_requirements_history`, `test_a_finding_is_resolved_once_accepted_and_answered` | Pass |
| AT-15 | US-10 | Analyst | Confirm, dismiss with reason, reclassify, merge, reopen | Each recorded; map updated; AI output kept | `test_finding_review.py` (confirm, dismissal, reclassify, merge, reopen tests) | Pass |
| AT-16 | US-12 | Merged change | View version history | Every version listed; members only | `test_review_merge.py::test_version_history_is_for_members_only`; frontend `version-history.test.tsx` | Pass |
| AT-17 | US-13 | Data in project | Open the dashboard | Counts equal database counts; filters narrow everything | `test_analytics.py::test_dashboard_counts_equal_database_counts`, `test_filters_narrow_everything_to_those_requirements` | Pass |
| AT-18 | US-52 | Member | Raise a concern on two requirements | Person finding + issue assigned to the owners; `ai_miss` unless analysis had flagged the pair | `test_concerns.py::test_a_concern_is_a_person_finding_with_an_issue`, `test_it_is_assigned_to_the_owners`, `test_not_an_ai_miss_when_the_analysis_already_flagged_the_pair` | Pass |
| AT-19 | US-56 | Two owners' requirements conflict | Run finishes | Issue opened for both owners | test_rule_checker.py::test_after_a_run_rule_conflicts_between_two_owners_open_an_issue | Pass |
| AT-20 | US-45 | Finding | Open suggestions; both owners prefer; accept | Three options; preferences marked; accepting returns a pre-fill and changes nothing | `test_suggestions.py::test_three_options_with_targets_resolved_to_requirements`, `test_both_owners_mark_a_preference`, `test_accepting_returns_a_prefill_and_changes_nothing` | Pass |
| AT-21 | US-57 | Project with rules | Finding / change request decided | Most specific rule wins; merge needs the decision owner, not a head count | `test_decision_rules.py::test_the_most_specific_rule_wins`, `test_merge_needs_the_decision_owner_not_a_head_count` | Pass |
| AT-22 | US-34, US-11 | Change request opened | Checks run | Report with conflicts, impact, findings delta, risk | `tests/consequences/test_consequences.py`; `test_review_merge.py::test_merge_writes_the_new_version_and_its_consequences` | Pass |
| AT-23 | US-38 | Events happen | Open inbox | Grouped, counted, marked read; no message text in payloads | `test_notifications.py::test_inbox_groups_counts_and_read`, `test_message_text_never_reaches_the_payload` | Pass |
| AT-24 | US-51 | Composer open | Type a vague requirement; ask pre-flight; improve wording | Lint issues; likely conflict found and nothing stored; original vs proposed wording | `test_authoring_aids.py::test_server_lint`, `test_preflight_finds_the_likely_conflict_and_stores_nothing`, `test_improve_wording_returns_original_and_proposed` | Pass |
| AT-25 | US-53 | Member | Comment, vote, watch, link | Owner, watchers, mentions notified; link drawn as a human edge and used by impact analysis | `test_social.py::test_a_comment_reaches_the_owner_the_watchers_and_the_people_it_mentions`, `test_a_link_is_drawn_as_a_human_edge_logged_and_used_by_impact_analysis` | Pass |
| AT-26 | US-61 | Approved baseline; BA with `srs.generate`, PM with `srs.publish` | Check readiness; generate the draft; accept, edit or regenerate sections; run the fidelity check; publish | Readiness blocks on open items unless a PM overrides with a reason; requirements inserted verbatim and locked; a missing or reworded requirement blocks publishing (DR-25); the first version is v1.0 and immutable | `tests/api/test_srs.py::test_readiness_blocks_on_open_items_and_a_manager_may_override_with_a_reason`, `test_the_system_inserts_requirements_verbatim_and_the_llm_writes_only_narrative`, `test_sections_are_accepted_edited_or_regenerated_and_requirements_are_locked`, `test_fidelity_lists_failures_in_words_and_blocks_publishing`, `test_a_clean_draft_is_published_as_v1_0_immutable_then_v1_1_compares_with_it`; frontend `tests/srs.test.tsx` (`SrsPage`) | Pass |
| AT-27 | US-41, US-59 | Published SRS; approved baseline | Export the SRS as Markdown, DOCX and PDF; download the template export and the open-items report | Files download with the exclusion note; the open-items report lists everything the export leaves out; another workspace gets 404 | `tests/api/test_srs.py::test_a_published_srs_exports_as_markdown_docx_and_pdf_with_the_exclusion_note`; `tests/api/test_exports.py::test_the_template_export_holds_only_the_approved_baseline_and_says_what_it_left_out`, `test_the_open_items_report_lists_everything_the_export_leaves_out`, `test_exports_stay_inside_the_workspace` | Pass |
| AT-28 | US-18 | Compliance Reviewer with `req.protect` | Protect a requirement; try to remove protection without a reason; open the compliance queue; view a protected requirement; export the audit trail | Everyone sees the protected flag; removal needs a reason (400); the queue lists what waits for sign-off; views are audited at most once a minute; the trail exports as JSON and CSV and is audited | `tests/api/test_compliance.py::test_a_compliance_reviewer_protects_a_requirement_and_everyone_sees_it`, `test_removing_protection_needs_a_reason`, `test_the_queue_lists_what_waits_for_a_compliance_reviewer`, `test_viewing_a_protected_requirement_is_audited_once_a_minute`, `test_the_trail_exports_as_json_and_csv_is_audited_and_immutable`; frontend `tests/compliance.test.tsx` | Pass |
| AT-29 | US-08, US-42, US-15 | Findings with proposed severities; a requirement with history; dismissed findings | Override a severity with a reason; open the requirement timeline; open the AI feedback report | The override is kept beside the system proposal; a protected finding needs a compliance reviewer; the timeline gathers versions, findings, reviews, votes and links, oldest first; dismissals are grouped and a pattern is surfaced at the threshold | `tests/api/test_severity_feedback.py::test_a_reviewer_overrides_severity_with_a_reason_and_the_proposal_is_kept`, `test_only_a_compliance_reviewer_changes_the_severity_of_a_protected_finding`, `test_the_feedback_report_groups_dismissals_and_surfaces_a_pattern_at_the_threshold`; `tests/api/test_timeline.py::test_the_timeline_gathers_everything_that_happened`, `test_the_timeline_filters_by_kind_and_orders_oldest_first` | Pass |
| AT-30 | US-55, US-50 | Project with change-log entries and a baseline | Open the Changes panel; filter; summarise since a baseline; move the time slider; preview a change request | Sentences newest first with filters and paging; summary since a baseline or my last visit; a frozen baseline shown read-only; the preview fades resolved edges and highlights new ones | `tests/api/test_changes.py::test_the_log_lists_sentences_newest_first_with_filters_and_paging`, `test_summary_since_a_baseline_and_since_my_last_visit`, `test_the_time_slider_shows_a_frozen_baseline_read_only`, `test_the_preview_fades_resolved_edges_and_glows_new_ones`; frontend `tests/change-log.test.tsx` | Pass |

## 4. Results Summary

| **Set** | **Cases** | **Pass** | **Fail** | **Not run** |
|---|---|---|---|---|
| Black-box | 53 | 53 | 0 | 0 |
| Acceptance | 30 | 30 | 0 | 0 |
| **Total** | **83** | **83** | **0** | **0** |

- Every case passes on `main` at `57d7906`. The login rate limit (BB-24) arrived with PR #125 on 28 Nov, and the Sprint 6 stories (AT-26 to AT-30) were merged on 29 Nov.
- Two related integration tests, `tests/integration/test_srs_fidelity.py::test_every_baseline_requirement_is_published_once_and_verbatim` and `::test_the_check_catches_proposed_text_and_a_shall_of_its_own`, were **skipped** in the evidence run because `eval/benchmark_v2` was not mounted in the test container. They back AT-26 but are not counted as its evidence.
- **Upload is not rate-limited** (`project-status.md` §3), so there is no black-box case for an upload limit.

## 5. Traceability: Story → Test Cases

| **Story** | **Black-box** | **Acceptance** |
|---|---|---|
| NFR-11 | BB-27 | — |
| NFR-27 | BB-28 | — |
| NFR-28 | BB-36 | — |
| NFR-35 | BB-24 | AT-02 |
| US-01 | BB-01, BB-02, BB-03, BB-04, BB-05, BB-06, BB-07, BB-08, BB-09 | AT-01 |
| US-02 | BB-10, BB-11, BB-12, BB-13, BB-14 | AT-01 |
| US-05 | BB-32, BB-34, BB-35, BB-39 | — |
| US-06 | BB-37 | — |
| US-07 | BB-38 | AT-13 |
| US-08 | — | AT-29 |
| US-09 | — | AT-14 |
| US-10 | BB-40, BB-41 | AT-15 |
| US-11 | — | AT-22 |
| US-12 | — | AT-16 |
| US-13 | — | AT-17 |
| US-14 | BB-49, BB-50 | AT-12 |
| US-15 | — | AT-29 |
| US-18 | — | AT-28 |
| US-19 | BB-15, BB-16, BB-17, BB-22, BB-23 | AT-01, AT-02 |
| US-24 | — | AT-05 |
| US-25 | BB-18, BB-19, BB-20, BB-21 | AT-01 |
| US-26 | — | AT-07 |
| US-27 | BB-25, BB-26 | — |
| US-28 | — | AT-08 |
| US-29 | BB-47, BB-48 | AT-09 |
| US-30 | — | AT-10 |
| US-31 | — | AT-11 |
| US-33 | BB-46 | AT-03 |
| US-34 | — | AT-22 |
| US-35 | BB-43, BB-44, BB-45 | AT-03 |
| US-37 | BB-42 | — |
| US-38 | BB-52 | AT-23 |
| US-40 | BB-51 | AT-03 |
| US-41 | — | AT-27 |
| US-42 | — | AT-29 |
| US-45 | — | AT-03, AT-20 |
| US-49 | BB-29 | — |
| US-50 | — | AT-30 |
| US-51 | — | AT-24 |
| US-52 | — | AT-18 |
| US-53 | BB-53 | AT-25 |
| US-55 | — | AT-30 |
| US-56 | — | AT-03, AT-19 |
| US-57 | — | AT-03, AT-21 |
| US-58 | BB-33 | AT-03 |
| US-59 | — | AT-27 |
| US-60 | BB-30, BB-31 | AT-05, AT-06 |
| US-61 | — | AT-26 |
