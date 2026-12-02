// Typed builders shared by the second round of coverage tests (US-07, US-10, US-14, US-36, US-37).
import type { Finding } from "../src/features/findings/api";
import type { GraphEdge, GraphNode, RequirementDetail } from "../src/features/map/api";

export const graphNode = (id: string, overrides: Partial<GraphNode> = {}): GraphNode => ({
  id,
  label: id.toUpperCase(),
  state: "Approved",
  group: null,
  owner_id: null,
  req_type: "functional",
  origin: "document",
  is_protected: false,
  open_issues: 0,
  x: 10,
  y: 20,
  ...overrides,
});

export const graphEdge = (
  id: string,
  source: string,
  target: string,
  overrides: Partial<GraphEdge> = {},
): GraphEdge => ({
  id,
  source,
  target,
  kind: "conflict",
  status: "flagged",
  severity: "high",
  confidence: 0.9,
  ...overrides,
});

export const finding = (overrides: Partial<Finding> = {}): Finding => ({
  id: "f1",
  project_id: "p1",
  source: "AI",
  category: "Conflicting",
  status: "flagged",
  severity: "high",
  confidence: 0.86,
  confidence_percent: 86,
  low_confidence: false,
  explanation: "The two timeouts cannot both hold.",
  evidence_spans: [],
  requirements: [
    {
      id: "r1",
      label: "REQ-001",
      body: "Sessions time out after 15 minutes.",
      state: "Approved",
      is_protected: false,
      origin: "document",
      section_heading: "Security",
      location: "3.1",
      document_id: "d1",
      origin_message_id: null,
    },
    {
      id: "r2",
      label: "REQ-002",
      body: "Sessions time out after 30 minutes.",
      state: "Proposed",
      is_protected: false,
      origin: "document",
      section_heading: "Security",
      location: "3.2",
      document_id: "d1",
      origin_message_id: null,
    },
  ],
  dependency_direction: null,
  vague_terms: [],
  missing_information: [],
  context_version: 1,
  prompt_version: "v2",
  analysis_run_id: null,
  created_at: "2026-11-01T10:00:00Z",
  ...overrides,
});

export const requirementDetail = (overrides: Partial<RequirementDetail> = {}): RequirementDetail => ({
  requirement_id: "r1",
  project_id: "p1",
  document_id: "d1",
  source_req_id: "REQ-001",
  body: "Sessions time out after 15 minutes.",
  location: "3.1",
  order_index: 0,
  stakeholder_group: "Security",
  is_protected: false,
  current_version: 2,
  state: "Proposed",
  origin: "document",
  owner_id: null,
  owner_name: null,
  section_heading: "Security",
  needs_review: false,
  review_reasons: [],
  req_type: "functional",
  priority: null,
  rationale: null,
  acceptance_criteria: [],
  tags: [],
  origin_message_id: null,
  signed_off_version: null,
  allowed_transitions: [],
  readiness: { analysis_current: true, open_high_findings: [], needs_signoff: false },
  transitions: [],
  ...overrides,
});

export const myPermissions = (granted: string[]) => ({
  workspace_id: "w1",
  project_id: "p1",
  role: { id: "r", name: "Analyst", is_default: true },
  permissions: granted,
  protected_only: [],
});

export const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 50, offset: 0 });
