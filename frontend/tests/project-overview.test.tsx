import { afterEach, describe, expect, it, vi } from "vitest";
import type { ProjectDashboard } from "../src/features/dashboard/api";
import { ProjectOverview } from "../src/features/projects/ProjectOverview";
import { mockApi, renderWithProviders, screen } from "./test-utils";

const BOARD: ProjectDashboard = {
  project_id: "p1",
  filters: {},
  suggested_filters: {},
  findings: {
    total: 5,
    by_category: { Conflicting: 5 },
    by_severity: { high: 2, medium: 3 },
    by_status: { flagged: 3, confirmed: 1, dismissed: 1 },
    by_source: { ai: 5 },
  },
  requirements: { total: 33, by_state: { Approved: 12, Proposed: 21 } },
  change_requests: { open: 0, by_risk: {} },
  issues: { open: 2, closed: 1, closed_by_reason: {}, auto_open: 1 },
};
const BASE = "/w/w1/p/p1";

afterEach(() => vi.restoreAllMocks());

describe("ProjectOverview", () => {
  it("shows the headline numbers, each linking to its page", async () => {
    mockApi({ "GET /api/v1/projects/p1/analytics": BOARD });
    renderWithProviders(<ProjectOverview projectId="p1" base={BASE} />);

    const findings = await screen.findByRole("link", { name: /Open findings/ });
    // Only flagged findings are open, matching Insights; confirmed and dismissed are reviewed.
    expect(findings).toHaveTextContent("3");
    expect(findings).toHaveTextContent("2 high severity");
    expect(findings).toHaveAttribute("href", `${BASE}/findings`);
    expect(screen.getByRole("link", { name: /Requirements/ })).toHaveTextContent("12 approved");
    expect(screen.getByRole("link", { name: /Open issues/ })).toHaveAttribute("href", `${BASE}/issues`);
    expect(screen.getByRole("link", { name: /Open change requests/ })).toHaveTextContent("Nothing waiting");
  });

  it("stays out of the way when the numbers cannot be loaded", async () => {
    const { calls } = mockApi({});
    const { container } = renderWithProviders(<ProjectOverview projectId="p1" base={BASE} />);
    await vi.waitFor(() => expect(calls.length).toBeGreaterThan(0));
    await vi.waitFor(() => expect(container.querySelector(".stat-grid")).toBeNull());
  });
});
