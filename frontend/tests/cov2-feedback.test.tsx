// Coverage for Insights › AI feedback (US-15, US-45, NFR-22): loading and failed reports, empty
// sections, patterns without a rate or reasons, missing outcome counts, and threshold validation.
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import { acceptanceRate } from "../src/features/feedback/api";
import { AiFeedbackPage } from "../src/features/feedback/AiFeedbackPage";
import { myPermissions } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const at = { route: "/w/w1/p/p1/insights/ai-feedback", path: "/w/:workspaceId/p/:projectId/insights/ai-feedback" };

const pattern = {
  pattern: "LINT-1",
  source: "rule",
  confirmed: 0,
  dismissed: 0,
  false_positive_rate: null,
  reasons: [],
  surfaced: false,
};

const report = (overrides: Record<string, unknown> = {}) => ({
  project_id: "p1",
  threshold: 3,
  self_training: false,
  categories: [],
  surfaced: [],
  suggestion_totals: {},
  ...overrides,
});

describe("AiFeedbackPage", () => {
  it("shows loading, then a failed report", async () => {
    mockApi({ "GET /api/v1/projects/p1/ai-feedback": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<AiFeedbackPage />, at);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The feedback report could not be loaded.");
  });

  it("says when nothing has been reviewed or surfaced, without a rate", async () => {
    mockApi({
      "GET /api/v1/projects/p1/ai-feedback": report(),
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    renderWithProviders(<AiFeedbackPage />, at);
    expect(await screen.findByText("No pattern has been dismissed 3 times or more.")).toBeInTheDocument();
    expect(screen.getByText("No finding has been reviewed yet.")).toBeInTheDocument();
    expect(await screen.findByText("A pattern is listed once it has been dismissed 3 times.")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Suggestion outcomes by category" });
    expect(within(table).getAllByText("0").length).toBeGreaterThan(0);
    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("shows surfaced patterns without reasons, closed categories and unrated patterns", async () => {
    mockApi({
      "GET /api/v1/projects/p1/ai-feedback": report({
        surfaced: [{ category: "Ambiguous", pattern: { ...pattern, dismissed: 4 } }],
        categories: [
          {
            category: "Duplicate",
            open: 1,
            confirmed: 0,
            dismissed: 0,
            suggestions: { accepted: 1 },
            patterns: [],
          },
          {
            category: "Ambiguous",
            open: 0,
            confirmed: 0,
            dismissed: 2,
            suggestions: {},
            patterns: [pattern],
          },
        ],
        suggestion_totals: { accepted: 1 },
      }),
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    renderWithProviders(<AiFeedbackPage />, at);
    const surfaced = await screen.findByRole("region", { name: "Patterns to look at (1)" });
    expect(within(surfaced).getByText(/dismissed 4 times \(— of decided\)/)).toBeInTheDocument();
    expect(within(surfaced).queryByText(/most often/)).not.toBeInTheDocument();
    const duplicate = screen.getByText("Duplicate", { selector: "strong" }).closest("details") as HTMLElement;
    expect(duplicate).not.toHaveAttribute("open");
    expect(within(duplicate).queryByRole("table")).not.toBeInTheDocument();
    const ambiguous = screen.getByRole("table", { name: "Ambiguous findings by pattern" });
    expect(within(ambiguous).getAllByText("—")).toHaveLength(2);
    const outcomes = screen.getByRole("table", { name: "Suggestion outcomes by category" });
    expect(within(outcomes).getByRole("rowheader", { name: "Duplicate" })).toBeInTheDocument();
    expect(within(outcomes).queryByRole("rowheader", { name: "Ambiguous" })).not.toBeInTheDocument();
    expect(screen.getByText("100%")).toBeInTheDocument();
  });

  it("validates the threshold and reports a refused or unreadable save", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/projects/p1/ai-feedback": report(),
      "GET /api/v1/me/permissions": myPermissions(["project.manage"]),
      "PUT /api/v1/projects/p1/ai-feedback/threshold": [403, { error: { code: "x", message: "Managers only" } }],
    });
    const { user } = renderWithProviders(<AiFeedbackPage />, at);
    const form = await screen.findByRole("form", { name: "Dismissal threshold" });
    const input = within(form).getByRole("spinbutton");
    for (const bad of ["0", "101", "2.5"]) {
      fireEvent.change(input, { target: { value: bad } });
      fireEvent.submit(form);
    }
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    fireEvent.change(input, { target: { value: "5" } });
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Managers only")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input2: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "PUT"
        ? new Response("garbled", { status: 200 })
        : new Response(JSON.stringify(String(input2).includes("permissions") ? myPermissions(["project.manage"]) : report())),
    );
    await user.click(within(form).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Could not save it")).toBeInTheDocument();
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(1));
  });
});

describe("acceptanceRate", () => {
  it("treats missing accept counts as zero", () => {
    expect(acceptanceRate({ rejected_meaning: 2 })).toBe(0);
    expect(acceptanceRate({ accepted_edited: 1, rejected_infeasible: 1 })).toBe(50);
    expect(acceptanceRate({ deferred: 3 })).toBeNull();
  });
});
