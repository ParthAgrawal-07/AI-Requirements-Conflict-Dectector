import { afterEach, describe, expect, it, vi } from "vitest";
import { BaselineList } from "../src/features/baselines/BaselineList";
import { SrsPage } from "../src/features/srs/SrsPage";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const permissions = (granted: string[]) => ({
  workspace_id: "w1",
  project_id: "p1",
  role: { id: "r", name: "Project Manager", is_default: false },
  permissions: granted,
  protected_only: [],
});

const srsBase = {
  project_id: "p1",
  baseline_id: null,
  baseline_revision: 4,
  requirements: 12,
  override_reason: null,
  llm_calls: 3,
  created_by: "u1",
  created_at: "2027-01-10T10:00:00Z",
  published_by: null,
  published_by_name: null,
  published_at: null,
};

const section = (key: string, title: string, extra: Record<string, unknown> = {}) => ({
  key,
  order: 1,
  title,
  kind: "narrative",
  body: `${title} text`,
  source: "llm",
  status: "pending",
  ai_pending: true,
  locked: false,
  regenerations: 0,
  instruction: null,
  note: null,
  llm_model: "gemini-2.5-flash",
  accepted_by: null,
  accepted_at: null,
  ...extra,
});

const draft = {
  ...srsBase,
  id: "s2",
  version_label: null,
  status: "draft",
  sections_total: 2,
  sections_accepted: 1,
  fidelity: null,
  readiness: [],
  sections: [
    section("1.1_purpose", "1.1 Purpose"),
    section("3_requirements", "3 Requirements", {
      kind: "requirements",
      source: "system",
      status: "accepted",
      ai_pending: false,
      locked: true,
      llm_model: null,
    }),
  ],
};

const published = {
  ...srsBase,
  id: "s1",
  version_label: "v1.0",
  status: "published",
  sections_total: 2,
  sections_accepted: 2,
  fidelity: { passed: true, checked_at: "2027-01-09T10:00:00Z", requirements_checked: 12, failures: [] },
  published_by: "u1",
  published_by_name: "Parth",
  published_at: "2027-01-09T11:00:00Z",
};

const openItems = {
  counts: { proposed_requirements: 3, open_findings: 1, open_change_requests: 0, open_issues: 0 },
  baseline_revision: 4,
  baseline_label: null,
};

const at = { route: "/w/w1/p/p1/baselines/srs", path: "/w/:workspaceId/p/:projectId/baselines/srs" };

describe("SrsPage", () => {
  it("shows the readiness checklist with links to what blocks it, and generation stays disabled", async () => {
    mockApi({
      "GET /api/v1/me/permissions?project=p1": permissions(["view", "srs.generate", "srs.publish"]),
      "GET /api/v1/projects/p1/srs": [],
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/srs/readiness": {
        baseline_id: null,
        baseline_revision: 4,
        requirements: 12,
        ready: false,
        checks: [
          { key: "open_questions", label: "Open questions", ok: true, count: 0, links: [] },
          {
            key: "high_findings",
            label: "Open High findings",
            ok: false,
            count: 1,
            links: [{ type: "finding", id: "f9", key: "F-9" }],
          },
          { key: "open_change_requests", label: "Open change requests", ok: true, count: 0, links: [] },
          { key: "open_issues", label: "Open issues", ok: true, count: 0, links: [] },
        ],
      },
    });
    const { user } = renderWithProviders(<SrsPage />, at);

    const card = await screen.findByRole("region", { name: "Readiness" });
    expect(await within(card).findByText(/1 open high findings/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "F-9" })).toHaveAttribute("href", "/w/w1/p/p1/findings?finding=f9");
    expect(within(card).getByRole("button", { name: "Generate draft" })).toBeDisabled();

    await user.click(within(card).getByRole("button", { name: "Override with a reason…" }));
    expect(within(card).getByRole("button", { name: "Generate with open items" })).toBeDisabled();
  });

  it("reviews a draft: AI sections are labelled, requirement sections locked, publish waits for fidelity", async () => {
    const { calls } = mockApi({
      "GET /api/v1/me/permissions?project=p1": permissions(["view", "srs.generate", "srs.publish"]),
      "GET /api/v1/projects/p1/srs": [draft],
      "GET /api/v1/srs/s2": draft,
      "PATCH /api/v1/srs/s2/sections/1.1_purpose": {
        ...draft,
        sections_accepted: 2,
        sections: [section("1.1_purpose", "1.1 Purpose", { status: "accepted", ai_pending: false }), draft.sections[1]],
      },
    });
    const { user } = renderWithProviders(<SrsPage />, at);

    const review = await screen.findByRole("region", { name: "Review" });
    expect(within(review).getByText(/1 of 2 sections accepted/)).toBeInTheDocument();
    const purpose = within(review).getByRole("article", { name: "1.1 Purpose" });
    expect(purpose.querySelector(".badge-ai")).toHaveTextContent("AI");
    expect(await within(review).findByRole("button", { name: "Publish" })).toBeDisabled();

    await user.click(await within(purpose).findByRole("button", { name: "Accept" }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === "PATCH" && c.path === "/api/v1/srs/s2/sections/1.1_purpose")).toBe(true),
    );
    const patch = calls.find((c) => c.method === "PATCH");
    expect(JSON.parse(String(patch?.body))).toMatchObject({ action: "accept" });

    await user.click(within(review).getByRole("button", { name: /3 Requirements/ }));
    const locked = within(review).getByRole("article", { name: "3 Requirements" });
    expect(within(locked).getByText(/inserted verbatim by the system/)).toBeInTheDocument();
    expect(within(locked).queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("lists published versions with exports and says what the export leaves out", async () => {
    mockApi({
      "GET /api/v1/me/permissions?project=p1": permissions(["view"]),
      "GET /api/v1/projects/p1/srs": [published],
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/srs/readiness": {
        baseline_id: null,
        baseline_revision: 4,
        requirements: 12,
        ready: true,
        checks: [],
      },
      "GET /api/v1/srs/s1/open-items": openItems,
    });
    renderWithProviders(<SrsPage />, at);

    const versions = await screen.findByRole("region", { name: "Published versions" });
    expect(within(versions).getByText("SRS v1.0")).toBeInTheDocument();
    for (const format of ["DOCX", "PDF", "MD"]) {
      expect(within(versions).getByRole("button", { name: format })).toBeInTheDocument();
    }
    expect(
      await within(versions).findByText(/Not included: 3 proposed requirements, 1 open finding/),
    ).toBeInTheDocument();
    // A viewer without srs.generate cannot start a draft.
    expect(await screen.findByRole("button", { name: "Generate draft" })).toBeDisabled();
  });
});

describe("BaselineList exports", () => {
  it("links to the updated SRS and exports each baseline", async () => {
    mockApi({
      "GET /api/v1/me/permissions?project=p1": permissions(["view"]),
      "GET /api/v1/projects/p1/open-items": openItems,
      "GET /api/v1/projects/p1/baselines": [
        {
          id: "b1",
          label: "v1.0",
          note: null,
          requirement_count: 12,
          baseline_revision: 4,
          created_by_name: "Parth",
          created_at: "2027-01-09T10:00:00Z",
        },
      ],
    });
    renderWithProviders(<BaselineList />, {
      route: "/w/w1/p/p1/baselines",
      path: "/w/:workspaceId/p/:projectId/baselines",
    });

    expect(screen.getByRole("link", { name: "Updated SRS →" })).toHaveAttribute("href", "/w/w1/p/p1/baselines/srs");
    expect(await screen.findByRole("button", { name: "Export v1.0 as PDF" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Template DOCX" })).toBeInTheDocument();
    expect(await screen.findByText(/Not included: 3 proposed requirements/)).toBeInTheDocument();
  });
});
