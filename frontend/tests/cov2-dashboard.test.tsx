// Coverage for Insights (US-13, FR-28, NFR-16): the role's suggested view, every filter, empty
// tiles, zero counts without links, unknown keys, and the workspace dashboard query.
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import type { ProjectDashboard } from "../src/features/dashboard/api";
import { useWorkspaceDashboard } from "../src/features/dashboard/api";
import { DashboardPage } from "../src/features/dashboard/DashboardPage";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const ME = {
  id: "u-me",
  email: "me@acme.in",
  full_name: "Me",
  platform_role: null,
  is_active: true,
  created_at: "2026-10-01T00:00:00Z",
  memberships: [],
};
const SESSION = {
  "POST /api/v1/auth/refresh": { access_token: "jwt", token_type: "bearer", expires_in: 3600 },
  "GET /api/v1/auth/me": ME,
};

const board = (overrides: Partial<ProjectDashboard> = {}): ProjectDashboard => ({
  project_id: "p1",
  filters: {},
  suggested_filters: {},
  findings: {
    total: 2,
    by_category: {},
    by_severity: { high: 2, unset: 1 },
    by_status: { flagged: 0, odd_status: 1 },
    by_source: { mystery: 1 },
  },
  requirements: { total: 0, by_state: {} },
  change_requests: { open: 1, by_risk: { unknown: 1 } },
  issues: { open: 0, closed: 2, closed_by_reason: {}, auto_open: 0 },
  ...overrides,
});

const at = { route: "/w/w1/p/p1/insights", path: "/w/:workspaceId/p/:projectId/insights" };

describe("DashboardPage", () => {
  it("starts on the suggested owner view and clears every filter", async () => {
    const { calls } = mockApi({ ...SESSION, "GET /api/v1/projects/p1/analytics": board({ suggested_filters: { owner: "u-me" } }) });
    const { user } = renderWithProviders(<DashboardPage />, { ...at, restoreSession: true });
    const filters = screen.getByRole("group", { name: "Filter the dashboard" });
    await waitFor(() => expect(within(filters).getByRole("checkbox", { name: "My requirements" })).toBeChecked());

    await user.selectOptions(within(filters).getByRole("combobox", { name: /Type/ }), "constraint");
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Priority/ }), "must");
    await user.type(within(filters).getByRole("textbox", { name: /Group/ }), "Ops");
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.path.includes("owner=u-me") &&
            c.path.includes("req_type=constraint") &&
            c.path.includes("priority=must") &&
            c.path.includes("group=Ops"),
        ),
      ).toBe(true),
    );
    await user.click(within(filters).getByRole("checkbox", { name: "My requirements" }));
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Type/ }), "");
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Priority/ }), "");
    await user.clear(within(filters).getByRole("textbox", { name: /Group/ }));
    expect(within(filters).getByRole("checkbox", { name: "My requirements" })).not.toBeChecked();
    expect(within(filters).queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();

    await user.click(within(filters).getByRole("checkbox", { name: "My requirements" }));
    await user.click(within(filters).getByRole("button", { name: "Clear filters" }));
    expect(within(filters).getByRole("checkbox", { name: "My requirements" })).not.toBeChecked();
  });

  it("links requirement states and change risks to their lists", async () => {
    mockApi({
      "GET /api/v1/projects/p1/analytics": board({
        findings: { ...board().findings, by_category: { Conflicting: 1 } },
        requirements: { total: 1, by_state: { Under_Review: 1 } },
        change_requests: { open: 1, by_risk: { low: 1 } },
      }),
    });
    renderWithProviders(<DashboardPage />, at);
    const findings = await screen.findByRole("region", { name: "Findings (2)" });
    expect(within(findings).getByRole("link", { name: "1" })).toHaveAttribute("href", "/w/w1/p/p1/findings?category=Conflicting");
    const requirements = screen.getByRole("region", { name: "Requirements (1)" });
    expect(within(requirements).getByText("Under Review")).toBeInTheDocument();
    expect(within(requirements).getByRole("link", { name: "1" })).toHaveAttribute("href", "/w/w1/p/p1/requirements?state=Under_Review");
    expect(within(screen.getByRole("region", { name: "Open change requests (1)" })).getByText("Low risk")).toBeInTheDocument();
  });

  it("shows empty tiles, zero counts as text and unknown keys as they are", async () => {
    mockApi({ "GET /api/v1/projects/p1/analytics": board() });
    renderWithProviders(<DashboardPage />, at);
    const findings = await screen.findByRole("region", { name: "Findings (2)" });
    expect(within(findings).getByText("None")).toBeInTheDocument();

    const severity = screen.getByRole("region", { name: "Findings by severity" });
    expect(within(severity).getByRole("link", { name: "2" })).toHaveAttribute("href", "/w/w1/p/p1/findings?severity=high");
    expect(within(severity).getByText("Not assessed")).toBeInTheDocument();
    expect(within(severity).queryByRole("link", { name: "1" })).not.toBeInTheDocument();

    const review = screen.getByRole("region", { name: "Findings by review" });
    expect(within(review).getByText("odd_status")).toBeInTheDocument();
    expect(within(review).queryByRole("link", { name: "0" })).not.toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Found by" })).getByText("mystery")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Open change requests (1)" })).getByText("Checks not run")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Issues" })).getByRole("link", { name: "2" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/issues?status=closed",
    );
  });

  it("says when the dashboard could not be loaded", async () => {
    mockApi({ "GET /api/v1/projects/p1/analytics": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<DashboardPage />, at);
    expect(await screen.findByRole("alert")).toHaveTextContent("The dashboard could not be loaded.");
  });
});

describe("useWorkspaceDashboard", () => {
  it("reads the workspace's per-project numbers", async () => {
    const { calls } = mockApi({ "GET /api/v1/workspaces/w1/analytics": { projects: [], totals: {} } });
    const client = new QueryClient();
    const { result } = renderHook(() => useWorkspaceDashboard("w1"), {
      wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
    });
    await waitFor(() => expect(result.current.data).toEqual({ projects: [], totals: {} }));
    expect(calls[0].path).toBe("/api/v1/workspaces/w1/analytics");
  });
});
