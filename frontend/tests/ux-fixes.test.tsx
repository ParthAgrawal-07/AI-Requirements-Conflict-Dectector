import { afterEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import { AccountPage } from "../src/features/auth/AccountPage";
import { BaselineList } from "../src/features/baselines/BaselineList";
import { ChannelList } from "../src/features/channels/ChannelList";
import { dayLabel, messageTime, startsNewDay } from "../src/features/channels/dates";
import { MembersTab } from "../src/features/members/MembersTab";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

const logout = vi.fn();
vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({
    user: {
      id: "u-me",
      full_name: "Asha Rao",
      email: "asha@acme.in",
      platform_role: null,
      memberships: [
        { workspace_id: "w1", workspace_name: "Acme Bank", role: { id: "r1", name: "Owner", is_default: true }, joined_at: "2026-10-01T00:00:00Z" },
      ],
    },
    token: "t",
    loading: false,
    logout,
  }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  logout.mockClear();
});

const perms = (granted: string[]) => ({
  workspace_id: "w1",
  project_id: "p1",
  role: { id: "r", name: "Owner", is_default: true },
  permissions: granted,
  protected_only: [],
});

describe("role change message", () => {
  it("names the role that was chosen, not the one the list still shows", async () => {
    const role = (id: string, name: string) => ({ id, name, is_default: true, description: null, permissions: ["view"], grantable_by_join_code: true });
    const member = (id: string, name: string, roleId: string, roleName: string) => ({
      user: { id, full_name: name, email: `${id}@acme.in` },
      role: { id: roleId, name: roleName, is_default: true },
      stakeholder_group: null,
      joined_at: "2026-10-01T00:00:00Z",
    });
    mockApi({
      "GET /api/v1/workspaces/w1/members": [member("u-me", "Asha Rao", "r-own", "Owner"), member("u-riya", "Riya", "r-dev", "Developer")],
      "GET /api/v1/workspaces/w1/roles": [role("r-own", "Owner"), role("r-dev", "Developer"), role("r-qa", "QA engineer")],
      "GET /api/v1/me/permissions": perms(["view", "members.manage"]),
      "GET /api/v1/workspaces/w1/needs-reassignment": [],
      "PATCH /api/v1/workspaces/w1/members/u-riya": member("u-riya", "Riya", "r-qa", "QA engineer"),
    });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />);
    const select = await screen.findByLabelText("Role of Riya");
    await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(3));

    await user.selectOptions(select, "r-qa");

    // The list still says Developer (it has not reloaded), yet the message must name QA engineer.
    expect(await screen.findByText("Riya is now QA engineer.")).toBeInTheDocument();
    expect(screen.queryByText("Riya is now Developer.")).not.toBeInTheDocument();
  });
});

describe("channels sidebar", () => {
  const CHANNEL = { id: "c1", project_id: "p1", name: "general", topic: null, is_private: false, is_default: true, archived_at: null, created_by: null, created_at: "2026-10-01T00:00:00Z", unread_count: 0, last_message_at: null };

  it("keeps showing channels when a refresh fails, and offers a retry when there are none to show", async () => {
    mockApi({ "GET /api/v1/projects/p1/channels": [500, { error: { code: "server_error", message: "boom" } }], "GET /api/v1/me/permissions": perms(["view"]) });
    renderWithProviders(<ChannelList workspaceId="w1" projectId="p1" />);
    expect(await screen.findByText(/Could not load channels/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("does not say channels are unavailable while they are listed", async () => {
    mockApi({ "GET /api/v1/projects/p1/channels": [CHANNEL], "GET /api/v1/me/permissions": perms(["view"]) });
    const { queryClient } = renderWithProviders(<ChannelList workspaceId="w1" projectId="p1" />);
    expect(await screen.findByRole("link", { name: /general/ })).toBeInTheDocument();
    // A later refetch fails: the data stays, so the list must stay and nothing says "unavailable".
    mockApi({ "GET /api/v1/projects/p1/channels": [500, { error: { code: "server_error", message: "boom" } }], "GET /api/v1/me/permissions": perms(["view"]) });
    await queryClient.refetchQueries({ queryKey: ["channels", "p1"] });
    expect(screen.getByRole("link", { name: /general/ })).toBeInTheDocument();
    expect(screen.queryByText(/unavailable|Could not load/)).not.toBeInTheDocument();
  });
});

describe("channel dates", () => {
  const now = new Date(2026, 10, 25, 15, 0); // 25 Nov 2026, local time
  it("names today and yesterday, and spells out any other day", () => {
    expect(dayLabel(new Date(2026, 10, 25, 9, 0).toISOString(), now)).toBe("Today");
    expect(dayLabel(new Date(2026, 10, 24, 23, 59).toISOString(), now)).toBe("Yesterday");
    expect(dayLabel(new Date(2026, 9, 3, 12, 0).toISOString(), now)).toMatch(/3 Oct 2026|Oct 3, 2026/);
  });
  it("starts a new day at the first message and wherever the day changes", () => {
    const a = new Date(2026, 10, 24, 23, 50).toISOString();
    const b = new Date(2026, 10, 25, 0, 10).toISOString();
    const c = new Date(2026, 10, 25, 8, 0).toISOString();
    expect(startsNewDay(a, undefined)).toBe(true);
    expect(startsNewDay(b, a)).toBe(true);
    expect(startsNewDay(c, b)).toBe(false);
  });
  it("shows only the clock for today and adds the date for earlier messages", () => {
    const today = messageTime(new Date(2026, 10, 25, 9, 5).toISOString(), now);
    const earlier = messageTime(new Date(2026, 10, 20, 9, 5).toISOString(), now);
    expect(today).not.toMatch(/Nov/);
    expect(earlier).toMatch(/20 Nov|Nov 20/);
  });
});

describe("baselines compare", () => {
  const baseline = (id: string, label: string, n: number) => ({
    id, project_id: "p1", label, note: null, baseline_revision: n, requirement_count: n * 2,
    created_by: null, created_by_name: "Asha", created_at: `2026-11-0${n}T10:00:00Z`,
  });
  const comparison = {
    base: baseline("b1", "v1.0", 1), target: baseline("b2", "v1.1", 2),
    added: [{ requirement_id: "r9", label: "REQ-9", version: 1, state: "Approved", body: "Export as PDF." }],
    changed: [], removed: [], unchanged: 3,
  };

  it("compares the two newest baselines on arrival and lets the pair be changed from the lists", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/baselines": [baseline("b2", "v1.1", 2), baseline("b1", "v1.0", 1)], // newest first
      "GET /api/v1/me/permissions": perms(["view"]),
      "GET /api/v1/baselines/b1/compare/b2": comparison,
      "GET /api/v1/baselines/b2/compare/b1": { ...comparison, base: comparison.target, target: comparison.base },
    });
    const { user } = renderWithProviders(
      <Routes><Route path="/w/:workspaceId/p/:projectId/baselines" element={<BaselineList />} /></Routes>,
      { route: "/w/w1/p/p1/baselines" },
    );

    expect(await screen.findByText("REQ-9", { exact: false })).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/api/v1/baselines/b1/compare/b2")).toBe(true);

    await user.click(screen.getByRole("button", { name: "Swap from and to" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/api/v1/baselines/b2/compare/b1")).toBe(true));
  });
});

describe("account page", () => {
  it("shows who you are and where you belong, and signs out only from its own button", async () => {
    mockApi({ "GET /api/v1/notifications/counts": { total: 4 } });
    const { user } = renderWithProviders(<AccountPage />, { route: "/account" });
    expect(screen.getByRole("heading", { name: "Asha Rao" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Acme Bank" })).toHaveAttribute("href", "/w/w1");
    expect(screen.getByText("Owner")).toBeInTheDocument();
    // A member of one workspace can still join another (US-25): the code page is one click away.
    expect(
      screen.getByRole("link", { name: "Join another workspace or project with a code" }),
    ).toHaveAttribute("href", "/join");
    expect(logout).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(logout).toHaveBeenCalledTimes(1);
  });
});

describe("app shell outside a project", () => {
  it("keeps the project you were in on the left in the inbox, and the avatar opens your account", async () => {
    localStorage.setItem("rcd.lastProject", JSON.stringify({ workspaceId: "w1", projectId: "p1" }));
    mockApi({
      "GET /api/v1/workspaces": [{ id: "w1", name: "Acme Bank" }],
      "GET /api/v1/workspaces/w1/projects": { items: [{ id: "p1", name: "Mobile Banking" }], total: 1, limit: 100, offset: 0 },
      "GET /api/v1/projects/p1/channels": [],
      "GET /api/v1/me/permissions": perms(["view"]),
      "GET /api/v1/notifications/counts": { total: 0 },
    });
    const { AppShell } = await import("../src/app/AppShell");
    renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/inbox" element={<p>inbox page</p>} />
        </Route>
      </Routes>,
      { route: "/inbox" },
    );

    expect(await screen.findByText("inbox page")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Findings" })).toHaveAttribute("href", "/w/w1/p/p1/findings");
    expect(screen.getByRole("link", { name: "Change requests" })).toHaveAttribute("href", "/w/w1/p/p1/changes");
    expect(screen.getByRole("link", { name: /Your account/ })).toHaveAttribute("href", "/account");
    expect(logout).not.toHaveBeenCalled();
    localStorage.clear();
  });
});
