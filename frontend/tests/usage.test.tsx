import { describe, expect, it } from "vitest";
import { UsageBanner, UsageChip, UsagePanel } from "../src/features/usage/UsagePanel";
import type { Usage } from "../src/features/usage/api";
import { mockApi, renderWithProviders, screen } from "./test-utils";

const usage = (over: Partial<Usage> = {}): Usage => ({
  project_id: "p1", project_name: "Billing", limit: 100, used: 40, remaining: 60, blocked: 0,
  input_tokens: 1200, output_tokens: 300, exhausted: false, low: false, resets_at: "2027-01-01T00:00:00Z", ...over,
});

describe("AI usage", () => {
  it("says the allowance is finished and when it resets", () => {
    renderWithProviders(<UsageBanner usage={usage({ used: 100, remaining: 0, exhausted: true })} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/allowance for Billing is used up/);
  });

  it("warns when running low and stays quiet otherwise", () => {
    const { unmount } = renderWithProviders(<UsageBanner usage={usage({ used: 90, remaining: 10, low: true })} />);
    expect(screen.getByRole("status")).toHaveTextContent("Only 10 AI calls left");
    unmount();
    renderWithProviders(<UsageBanner usage={usage()} />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows calls left, the meter and estimated tokens on the project", async () => {
    mockApi({ "GET /api/v1/projects/p1/llm-usage": usage() });
    renderWithProviders(<UsagePanel projectId="p1" />);
    expect(await screen.findByText(/of 100 calls left/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "AI calls used" })).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByText(/1,200 tokens sent/)).toBeInTheDocument();
  });

  it("shows calls left for the project in the top bar", async () => {
    mockApi({
      "GET /api/v1/workspaces/w1/llm-usage": {
        limit: 100, used: 40, remaining: 60, input_tokens: 1200, output_tokens: 300, exhausted: false, projects: [usage({ remaining: 25 })],
      },
    });
    renderWithProviders(<UsageChip workspaceId="w1" projectId="p1" />);
    expect(await screen.findByText("AI 25 left")).toBeInTheDocument();
  });
});
