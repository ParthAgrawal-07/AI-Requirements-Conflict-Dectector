// Coverage for the inbox and the bell (US-38): groups, unread-only, read and unread rows, marking
// read by opening a row, the empty state and a three-digit count.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Notification } from "../src/features/notifications/api";
import { Bell } from "../src/features/notifications/Bell";
import { Inbox } from "../src/features/notifications/Inbox";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const row = (id: string, read: boolean): Notification => ({
  id,
  kind: "review_requested",
  group: "review",
  workspace_id: "w1",
  project_id: "p1",
  subject_type: "change_request",
  subject_id: "cr1",
  actor_id: null,
  payload: { title: `Notification ${id}`, key: "RCR-1", url: "/somewhere" },
  read,
  updated_at: "2026-11-01T10:00:00Z",
});

const COUNTS = { total: 120, review: 1, assigned: 0, mentioned: 0, watching: 0, results: 0, join_requests: 0 };

describe("Inbox", () => {
  it("switches groups and unread-only, marks a row read by opening it", async () => {
    const { calls } = mockApi({
      "GET /api/v1/notifications/counts": COUNTS,
      "GET /api/v1/notifications": [row("n1", false), row("n2", true)],
      "POST /api/v1/notifications/read": { marked: 1 },
    });
    const { user } = renderWithProviders(<Inbox />);
    const list = await screen.findByRole("region", { name: "Notifications" });
    expect(await within(list).findByText("Unread:")).toBeInTheDocument();
    expect(within(list).getByText("Read:")).toBeInTheDocument();
    expect(within(list).getByText("Review requested")).toBeInTheDocument();
    expect(within(list).getByText("Your review is required")).toBeInTheDocument();

    await user.click(within(list).getByRole("link", { name: "Notification n2" }));
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await user.click(within(list).getByRole("link", { name: "Notification n1" }));
    await waitFor(() => expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ ids: ["n1"] }));

    const all = within(list).getByRole("button", { name: "All" });
    await user.click(all);
    expect(all).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(calls.some((c) => c.path === "/api/v1/notifications")).toBe(true));
    const groups = screen.getByRole("navigation", { name: "Inbox groups" });
    await user.click(within(groups).getByRole("button", { name: /Assigned/ }));
    expect(within(groups).getByRole("button", { name: /Assigned/ })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(groups).getByRole("button", { name: /Everything/ }));
    expect(within(groups).getByRole("button", { name: /Everything/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("says when there is nothing", async () => {
    mockApi({ "GET /api/v1/notifications/counts": { ...COUNTS, total: 0, review: 0 }, "GET /api/v1/notifications": [] });
    renderWithProviders(<Inbox />);
    expect(await screen.findByText("You are up to date")).toBeInTheDocument();
  });
});

describe("Bell", () => {
  it("caps a large count at 99+", async () => {
    mockApi({ "GET /api/v1/notifications/counts": COUNTS });
    renderWithProviders(<Bell />);
    const bell = await screen.findByRole("link", { name: "Inbox, 120 unread" });
    expect(bell).toHaveTextContent("99+");
  });
});
