// Shared change-request fixtures for the coverage tests (US-33, US-34, US-35): the sample
// request of the Detailed Sprint Guide, as in change-requests.test.tsx.
import type { ChangeRequest, Checks, Review, Reviews } from "../src/features/changes/api";

// The sample request of the Detailed Sprint Guide (fixtures/rcr_sample.json): REQ-014's
// inactivity timeout 30 → 10 minutes, resolving the auto conflict issue ISS-12.
export const change = (overrides: Partial<ChangeRequest> = {}): ChangeRequest => ({
  id: "cr1",
  project_id: "p1",
  number: 34,
  key: "RCR-34",
  requirement: { id: "r14", label: "REQ-014", state: "Approved", current_version: 2, is_protected: false, owner_id: "u-riya" },
  kind: "modify",
  status: "open",
  base_version: 2,
  proposal_revision: 1,
  proposed_body: "When the user is inactive for 10 minutes, the system shall end the session.",
  base_body: "When the user is inactive for 30 minutes, the system shall end the session.",
  current_body: "When the user is inactive for 30 minutes, the system shall end the session.",
  reason: "Audit finding A-17: idle sessions must end within 10 minutes",
  proposer: { id: "u-arjun", full_name: "Arjun" },
  resolves: [{ id: "i12", key: "ISS-12", title: "Conflict between REQ-014 and REQ-031", status: "open" }],
  merged_version: null,
  merged_at: null,
  closed_at: null,
  close_reason: null,
  created_at: "2026-12-10T09:00:00Z",
  updated_at: "2026-12-10T09:00:00Z",
  ...overrides,
});
export const review = (overrides: Partial<Review> = {}): Review => ({
  id: "rv1",
  reviewer: { id: "u-riya", full_name: "Riya" },
  decision: "approve",
  rationale: null,
  proposal_revision: 1,
  reviewed_base_version: 2,
  dismissed: false,
  comments: [],
  created_at: "2026-12-10T10:00:00Z",
  ...overrides,
});
export const REVIEWS: Reviews = {
  requests: [
    { reviewer: { id: "u-riya", full_name: "Riya" }, required: true, reason: "owner", approved: true },
    { reviewer: { id: "u-meera", full_name: "Meera" }, required: true, reason: "direct_conflict", approved: false },
  ],
  reviews: [review({ id: "rv0", proposal_revision: 0, dismissed: true, created_at: "2026-12-10T09:30:00Z" }), review()],
};
export const CHECKS: Checks = {
  state: "done",
  stale_reasons: [],
  report: {
    id: "rep1",
    proposal_revision: 1,
    base_version: 2,
    baseline_revision: 4,
    risk_level: "medium",
    risk_reasons: ["3–10 requirements affected"],
    affected: [
      { requirement_id: "r31", label: "REQ-031", depth: 1, relation: "conflict_partner", reason: "Conflicting finding", status: "confirmed", owner_id: "u-meera", stakeholder_group: null, is_protected: false, finding_id: "f1", path: ["REQ-014", "REQ-031"] },
      { requirement_id: "r40", label: "REQ-040", depth: 2, relation: "semantic_similarity", reason: "Shares a constraint", status: "potential", owner_id: null, stakeholder_group: null, is_protected: true, finding_id: null, path: ["REQ-014", "REQ-031", "REQ-040"] },
    ],
    checks: [
      { key: "conflicts", title: "Conflicts", status: "pass", message: "Resolves the conflict with REQ-031", details: {} },
      { key: "duplicates", title: "Duplicates", status: "warning", message: "1 possible duplicate", details: { labels: ["REQ-077"] } },
      { key: "protected", title: "Protected", status: "info", message: "Nothing protected is touched directly", details: {} },
    ],
    findings_delta: {
      resolved: [{ finding_id: "f1", category: "Conflicting", requirement_ids: ["r14", "r31"], labels: ["REQ-014", "REQ-031"], source: "ai", reason: "No longer holds with the new text" }],
      new: [],
      still_open: [],
      must_rerun: [{ finding_id: null, category: "semantic_similarity", requirement_ids: ["r14", "r40"], labels: ["REQ-014", "REQ-040"], source: "ai", reason: "Two steps away through REQ-031: re-run before approving" }],
    },
    narrative: { label: "AI", summary: "Shortening the timeout resolves the conflict with REQ-031.", points: [], cited_ids: ["REQ-031"], prompt_version: "v1", model: "gemini-2.5-flash" },
    is_stale: false,
    llm_calls: 1,
    created_at: "2026-12-10T09:01:00Z",
  },
};
export const permissions = (granted: string[]) => ({
  workspace_id: "w1",
  project_id: "p1",
  role: { id: "r", name: "Analyst", is_default: true },
  permissions: granted,
  protected_only: [],
});
export const MEMBERS = [
  { user: { id: "u-riya", full_name: "Riya", email: "r@x" }, role: { id: "r", name: "PM" }, stakeholder_group: null, joined_at: "2026-11-01T00:00:00Z" },
  { user: { id: "u-meera", full_name: "Meera", email: "m@x" }, role: { id: "r", name: "Analyst" }, stakeholder_group: null, joined_at: "2026-11-01T00:00:00Z" },
];
