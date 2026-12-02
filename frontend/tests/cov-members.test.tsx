// Coverage for the members board: members, roles, join codes, join requests, decision rules and
// project settings (US-06, US-25, US-26, US-49, US-57).
import { afterEach, describe, expect, it, vi } from "vitest";
import { DecisionRulesTab } from "../src/features/members/DecisionRulesTab";
import { describeMatch, type DecisionRule } from "../src/features/members/decisionRules";
import { JoinCodesTab } from "../src/features/members/JoinCodesTab";
import { JoinRequestsTab } from "../src/features/members/JoinRequestsTab";
import { MembersTab } from "../src/features/members/MembersTab";
import { ProjectSettings } from "../src/features/members/ProjectSettings";
import { describeRole, RoleEditor } from "../src/features/members/RoleEditor";
import { RolesTab } from "../src/features/members/RolesTab";
import { ApiError } from "../src/api/client";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({ user: { id: "u-me", full_name: "Me" }, token: "t", loading: false }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const perms = (permissions: string[]) => ({
  "GET /api/v1/me/permissions": { role: { name: "Owner" }, permissions, protected_only: [] },
});
const role = (id: string, name: string, permissions: string[], extra: Record<string, unknown> = {}) => ({
  id,
  name,
  is_default: true,
  description: null,
  permissions,
  grantable_by_join_code: true,
  ...extra,
});
const ROLES = [
  role("r-own", "Owner", ["view", "workspace.manage"], { grantable_by_join_code: false }),
  role("r-dev", "Developer", ["view", "req.propose"]),
  role("r-cr", "Client reviewer", ["view", "req.comment"], { is_default: false, description: "Clients" }),
];
const member = (id: string, name: string, roleId = "r-dev", roleName = "Developer") => ({
  user: { id, full_name: name, email: `${id}@acme.in` },
  role: { id: roleId, name: roleName, is_default: true },
  stakeholder_group: null,
  joined_at: "2026-10-01T00:00:00Z",
});
const err = (status: number, message: string) => [status, { error: { code: "x", message } }];
const notJson = async () => new Response("{bad", { status: 200 });

describe("MembersTab", () => {
  const base = {
    "GET /api/v1/workspaces/w1/members": [member("u-me", "Me", "r-own", "Owner"), member("u-riya", "Riya")],
    "GET /api/v1/workspaces/w1/roles": ROLES,
  };

  it("shows plain role names to a member who cannot manage", async () => {
    mockApi({ ...base, ...perms([]) });
    renderWithProviders(<MembersTab workspaceId="w1" />);
    const riya = (await screen.findByText("Riya")).closest("tr")!;
    expect(within(riya).getByText("Developer")).toBeInTheDocument();
    expect(within(riya).queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("(you)")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Needs reassignment" })).not.toBeInTheDocument();
  });

  it("reports failed role changes, removals and leaving", async () => {
    vi.stubGlobal("confirm", () => true);
    const { fetchMock } = mockApi({
      ...base,
      ...perms(["members.manage"]),
      "GET /api/v1/workspaces/w1/needs-reassignment": [
        { kind: "requirement", id: "q1", project_id: "p1", label: null, former_owner_id: "g", former_owner_name: "Sam" },
      ],
      "PATCH /api/v1/workspaces/w1/members/u-riya": err(403, "Not above your own role"),
      "DELETE /api/v1/workspaces/w1/members/u-riya": err(409, "Last owner"),
      "POST /api/v1/workspaces/w1/leave": err(409, "You are the last owner"),
    });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />);
    expect(await screen.findByText("Unnumbered requirement")).toBeInTheDocument();

    const select = await screen.findByLabelText("Role of Riya");
    await waitFor(() => expect(within(select).getAllByRole("option")).toHaveLength(3));
    await user.selectOptions(select, "r-cr");
    expect(await screen.findByText("Not above your own role")).toBeInTheDocument();

    const riya = screen.getByText("Riya").closest("tr")!;
    await user.click(within(riya).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Last owner")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Leave workspace" }));
    expect(await screen.findByText("You are the last owner")).toBeInTheDocument();

    fetchMock.mockImplementation(notJson);
    await user.selectOptions(select, "r-dev");
    expect(await screen.findByText("The role could not be changed.")).toBeInTheDocument();
    await user.click(within(riya).getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("The member could not be removed.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Leave workspace" }));
    expect(await screen.findByText("You could not leave.")).toBeInTheDocument();
  });

  it("names an unknown role 'updated' and does nothing when a confirm is declined", async () => {
    vi.stubGlobal("confirm", () => false);
    const { calls } = mockApi({
      "GET /api/v1/workspaces/w1/members": base["GET /api/v1/workspaces/w1/members"],
      ...perms(["members.manage"]),
      "PATCH /api/v1/workspaces/w1/members/u-riya": member("u-riya", "Riya"),
    });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />);
    // The roles list has not loaded, so the new role has no name to show.
    const select = await screen.findByLabelText("Role of Riya");
    fireEvent.change(select, { target: { value: "r-gone" } });
    expect(await screen.findByText("Riya is now updated.")).toBeInTheDocument();

    const riya = screen.getByText("Riya").closest("tr")!;
    await user.click(within(riya).getByRole("button", { name: "Remove" }));
    await user.click(screen.getByRole("button", { name: "Leave workspace" }));
    expect(calls.some((c) => c.method === "DELETE" || c.path.endsWith("/leave"))).toBe(false);
  });

  it("leaves the workspace and goes home", async () => {
    vi.stubGlobal("confirm", () => true);
    mockApi({ ...base, ...perms([]), "POST /api/v1/workspaces/w1/leave": [204, null] });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />, { route: "/w/w1", path: "/w/:id" });
    await user.click(await screen.findByRole("button", { name: "Leave workspace" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
  });

  it("sets a member's role per project, never offering ownership", async () => {
    const { calls, fetchMock } = mockApi({
      ...base,
      ...perms(["members.manage"]),
      "GET /api/v1/workspaces/w1/projects": {
        items: [{ id: "p1", name: "Mobile" }, { id: "p2", name: "Portal" }],
        total: 2,
        limit: 100,
        offset: 0,
      },
      "GET /api/v1/projects/p1/members": [
        { user_id: "u-riya", full_name: "Riya", role_override: { id: "r-cr", name: "Client reviewer" }, added_at: "" },
      ],
      "GET /api/v1/projects/p2/members": [{ user_id: "u-riya", full_name: "Riya", role_override: null, added_at: "" }],
      "PUT /api/v1/projects/p1/members/u-riya": { user_id: "u-riya" },
      "PUT /api/v1/projects/p2/members/u-riya": err(403, "Cannot give that"),
    });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />);
    const riya = (await screen.findByText("Riya")).closest("tr")!;
    await user.click(within(riya).getByRole("button", { name: "Project roles" }));
    const drawer = await screen.findByRole("dialog", { name: "Riya in each project" });
    const mobile = await within(drawer).findByLabelText("Mobile");
    await waitFor(() => expect(mobile).toHaveValue("r-cr"));
    expect(within(mobile).queryByRole("option", { name: "Owner" })).not.toBeInTheDocument();

    await user.selectOptions(mobile, "");
    await waitFor(() =>
      expect(JSON.parse(String(calls.find((c) => c.method === "PUT")!.body))).toEqual({ role_override_id: null }),
    );
    const portal = within(drawer).getByLabelText("Portal");
    expect(portal).toHaveValue("");
    await user.selectOptions(portal, "r-dev");
    expect(await screen.findByText("Cannot give that")).toBeInTheDocument();
    fetchMock.mockImplementation(notJson);
    await user.selectOptions(portal, "r-cr");
    expect(await screen.findByText("The project role could not be set.")).toBeInTheDocument();

    await user.click(within(drawer).getByRole("button", { name: /close/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("opens project roles before the roles and projects load", async () => {
    mockApi({ "GET /api/v1/workspaces/w1/members": base["GET /api/v1/workspaces/w1/members"], ...perms(["members.manage"]) });
    const { user } = renderWithProviders(<MembersTab workspaceId="w1" />);
    const riya = (await screen.findByText("Riya")).closest("tr")!;
    await user.click(await within(riya).findByRole("button", { name: "Project roles" }));
    expect(await screen.findByRole("dialog", { name: "Riya in each project" })).toBeInTheDocument();
  });
});

describe("RoleEditor and RolesTab (US-49)", () => {
  const CATALOGUE = [
    { name: "view", description: "See dashboards", group: "Workspace" },
    { name: "workspace.manage", description: "Own the workspace", group: "Workspace" },
    { name: "req.propose", description: "Propose", group: "Requirements" },
    { name: "req.comment", description: "Comment", group: "Requirements" },
  ];

  it("describes empty, read-only, permission-less and all-powerful roles", () => {
    expect(describeRole([])).toBe("This role can do nothing yet: tick at least one permission.");
    expect(describeRole(["export"])).toMatch(/^This role can, but not propose/);
    const all = ["req.propose", "message.post", "req.comment", "rcr.review", "rcr.merge", "finding.review",
      "members.manage", "channel.manage", "baseline.manage"];
    expect(describeRole(all)).toMatch(/and manage the baseline\.$/);
    expect(describeRole(["req.propose", "view", "message.post", "req.comment", "rcr.review", "rcr.merge",
      "finding.review", "members.manage", "channel.manage"])).toMatch(/, but not manage the baseline\.$/);
  });

  it("edits a custom role, unticking and ticking permissions", async () => {
    mockApi({ "GET /api/v1/permissions": CATALOGUE });
    const onSave = vi.fn(async () => undefined);
    const onClose = vi.fn();
    const { user } = renderWithProviders(
      <RoleEditor open role={ROLES[2]} heldByMe={new Set(["view", "req.propose"])} onSave={onSave} onClose={onClose} />,
    );
    expect(screen.getByRole("dialog", { name: "Edit Client reviewer" })).toBeInTheDocument();
    expect(screen.getByLabelText("Description (optional)")).toHaveValue("Clients");
    const comment = await screen.findByRole("checkbox", { name: /Comment/ });
    expect(screen.queryByText(/you do not hold it/)).not.toBeInTheDocument();
    expect(screen.queryByText("Own the workspace")).not.toBeInTheDocument();
    await user.click(comment);
    // Once unticked, a permission you do not hold cannot be ticked again.
    expect(comment).toBeDisabled();
    expect(screen.getByText(/you do not hold it/)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Propose/ }));
    await user.clear(screen.getByLabelText("Description (optional)"));
    await user.click(screen.getByRole("button", { name: "Save role" }));
    expect(onSave).toHaveBeenCalledWith({ name: "Client reviewer", description: null, permissions: ["req.propose", "view"] });
    expect(onClose).toHaveBeenCalled();
  });

  it("shows save failures and a catalogue that could not load", async () => {
    mockApi({ "GET /api/v1/permissions": err(500, "down") });
    const onSave = vi
      .fn<() => Promise<unknown>>()
      .mockRejectedValueOnce(new ApiError(409, "dup", "That name is taken"))
      .mockRejectedValueOnce(new Error("x"));
    const { user } = renderWithProviders(
      <RoleEditor open role={null} heldByMe={new Set()} onSave={onSave} onClose={vi.fn()} />,
    );
    expect(await screen.findByText("The permission list could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByRole("group")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Name"), "QA");
    await user.click(screen.getByRole("button", { name: "Create role" }));
    expect(await screen.findByText("That name is taken")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create role" }));
    expect(await screen.findByText("The role could not be saved.")).toBeInTheDocument();
  });

  it("lets a manager edit and delete a custom role, and reports a failed delete", async () => {
    const confirm = vi.fn(() => true);
    vi.stubGlobal("confirm", confirm);
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/workspaces/w1/roles": ROLES,
      "GET /api/v1/permissions": CATALOGUE,
      ...perms(["roles.manage", "view", "req.comment"]),
      "PATCH /api/v1/roles/r-cr": ROLES[2],
      "DELETE /api/v1/roles/r-cr": err(409, "Role in use"),
    });
    const { user } = renderWithProviders(<RolesTab workspaceId="w1" />);
    const card = (await screen.findByText("Client reviewer")).closest("li")!;
    expect(within(card).getByText("Clients")).toBeInTheDocument();
    expect(within(card).getByText("custom")).toBeInTheDocument();
    expect(screen.getByText("not by join code")).toBeInTheDocument();

    await user.click(await within(card).findByRole("button", { name: "Edit" }));
    await user.click(await screen.findByRole("button", { name: "Save role" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));

    await user.click(within(card).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Role in use")).toBeInTheDocument();
    fetchMock.mockImplementation(notJson);
    await user.click(within(card).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("The role could not be deleted.")).toBeInTheDocument();

    confirm.mockReturnValue(false);
    const before = calls.length;
    await user.click(within(card).getByRole("button", { name: "Delete" }));
    expect(calls.length).toBe(before);
  });

  it("works before the catalogue loads", async () => {
    mockApi({ "GET /api/v1/workspaces/w1/roles": ROLES, ...perms(["roles.manage"]) });
    const { user } = renderWithProviders(<RolesTab workspaceId="w1" />);
    await user.click(await screen.findByRole("button", { name: "+ Custom role" }));
    expect(await screen.findByRole("dialog", { name: "New custom role" })).toBeInTheDocument();
  });
});

const CODE = {
  id: "c1",
  workspace_id: "w1",
  project_id: null,
  code_hint: "4XPA",
  role: { id: "r-dev", name: "Developer", is_default: true },
  expires_at: "2026-10-30T00:00:00Z",
  max_uses: 20,
  uses: 3,
  requires_approval: false,
  status: "active",
  created_by: "u1",
  created_at: "2026-10-23T00:00:00Z",
  revoked_at: null,
};

describe("JoinCodesTab (US-25)", () => {
  const base = {
    "GET /api/v1/workspaces/w1/roles": ROLES,
    "GET /api/v1/workspaces/w1/projects": { items: [{ id: "p1", name: "Mobile" }], total: 1, limit: 100, offset: 0 },
    "GET /api/v1/workspaces/w1/join-requests": [],
  };

  it("lists codes of every status and kind", async () => {
    mockApi({
      ...base,
      "GET /api/v1/workspaces/w1/join-codes": [
        { ...CODE, id: "a", code_hint: "AAAA", project_id: "p1", requires_approval: true, max_uses: null },
        { ...CODE, id: "b", code_hint: "BBBB", project_id: "p-gone", status: "revoked" },
        { ...CODE, id: "c", code_hint: "CCCC", status: "expired" },
        { ...CODE, id: "d", code_hint: "DDDD", status: "exhausted" },
      ],
    });
    renderWithProviders(<JoinCodesTab workspaceId="w1" />);
    const a = (await screen.findByText("…AAAA")).closest("tr")!;
    await waitFor(() => expect(within(a).getByText("Mobile")).toBeInTheDocument());
    expect(within(a).getByText("approval")).toBeInTheDocument();
    expect(within(a).getByText("3 / ∞")).toBeInTheDocument();
    const b = screen.getByText("…BBBB").closest("tr")!;
    expect(within(b).getByText("Project")).toBeInTheDocument();
    expect(within(b).getByText("revoked")).toBeInTheDocument();
    expect(within(b).queryByRole("button")).not.toBeInTheDocument();
    expect(within(screen.getByText("…CCCC").closest("tr")!).getByText("expired")).toBeInTheDocument();
    expect(within(screen.getByText("…DDDD").closest("tr")!).getByText("used up")).toBeInTheDocument();
    expect(screen.getByText("Nobody is waiting.")).toBeInTheDocument();
  });

  it("says when there are no codes", async () => {
    mockApi({ ...base, "GET /api/v1/workspaces/w1/join-codes": [] });
    renderWithProviders(<JoinCodesTab workspaceId="w1" />);
    expect(await screen.findByText("No join codes yet.")).toBeInTheDocument();
  });

  it("creates a project code with no use limit, copies it and its link", async () => {
    const { calls } = mockApi({
      ...base,
      "GET /api/v1/workspaces/w1/join-codes": [],
      "POST /api/v1/workspaces/w1/join-codes": [201, { ...CODE, id: "c2", code: "K7QM 4XPA" }],
    });
    const { user } = renderWithProviders(<JoinCodesTab workspaceId="w1" />);
    // After setup: user-event installs its own clipboard stub.
    const writeText = vi
      .fn<(text: string) => Promise<void>>()
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error("denied"));
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await screen.findByRole("option", { name: "Project: Mobile" });
    await user.selectOptions(screen.getByLabelText("Gives access to"), "p1");
    await user.selectOptions(screen.getByLabelText("Role"), "r-cr");
    await user.click(screen.getByLabelText(/1 day/));
    await user.clear(screen.getByLabelText("Max uses"));
    await user.click(screen.getByRole("button", { name: "Create code" }));
    expect(await screen.findByText("K7QM 4XPA")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({
      role_id: "r-cr",
      project_id: "p1",
      expires_in_days: 1,
      max_uses: null,
      requires_approval: false,
    });

    await user.click(screen.getByRole("button", { name: "Copy code" }));
    expect(await screen.findByText("Code copied.")).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith("K7QM 4XPA");
    await user.click(screen.getByRole("button", { name: "Copy link" }));
    expect(await screen.findByText("Could not copy. Select the link and copy it by hand.")).toBeInTheDocument();
    expect(writeText).toHaveBeenLastCalledWith(`${window.location.origin}/join/K7QM%204XPA`);
  });

  it("refuses a bad use limit and shows the server's or a generic refusal", async () => {
    const { calls, fetchMock } = mockApi({
      ...base,
      "GET /api/v1/workspaces/w1/join-codes": [],
      "POST /api/v1/workspaces/w1/join-codes": err(400, "Role not grantable"),
    });
    const { user } = renderWithProviders(<JoinCodesTab workspaceId="w1" />);
    const max = screen.getByLabelText("Max uses");
    await screen.findByRole("option", { name: "Developer" });
    for (const bad of ["0", "1.5"]) {
      await user.clear(max);
      await user.type(max, bad);
      await user.click(screen.getByRole("button", { name: "Create code" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(/Max uses must be a whole number/);
    }
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await user.clear(max);
    await user.type(max, "5");
    await user.click(screen.getByRole("button", { name: "Create code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Role not grantable");
    fetchMock.mockImplementation(notJson);
    await user.click(screen.getByRole("button", { name: "Create code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not create the code.");
  });

  it("cannot create a code while no role can be given", async () => {
    mockApi({ "GET /api/v1/workspaces/w1/join-requests": [] });
    renderWithProviders(<JoinCodesTab workspaceId="w1" />);
    expect(screen.getByRole("button", { name: "Create code" })).toBeDisabled();
  });
});

describe("JoinRequestsTab (US-25)", () => {
  const request = (id: string, name: string, minutesAgo: number) => ({
    id,
    workspace_id: "w1",
    project_id: null,
    join_code_id: "c1",
    user: { id: `u-${id}`, full_name: name, email: `${id}@acme.in` },
    role: { id: "r-dev", name: "Developer", is_default: true },
    status: "pending",
    created_at: new Date(Date.now() - minutesAgo * 60_000).toISOString(),
    decided_by: null,
    decided_at: null,
  });

  it("says how long each has waited, denies, and reports failures", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/workspaces/w1/join-requests": [request("a", "Ana", 5), request("b", "Bo", 180), request("c", "Cy", 3 * 1440)],
      "POST /api/v1/workspaces/w1/join-requests/a/decision": { status: "denied" },
      "POST /api/v1/workspaces/w1/join-requests/b/decision": err(409, "Already decided"),
    });
    const { user } = renderWithProviders(<JoinRequestsTab workspaceId="w1" roles={ROLES} />);
    expect(await screen.findByText("3 waiting")).toBeInTheDocument();
    expect(screen.getByText("5 minutes ago")).toBeInTheDocument();
    expect(screen.getByText("3 hours ago")).toBeInTheDocument();
    expect(screen.getByText("3 days ago")).toBeInTheDocument();

    const ana = screen.getByText("Ana").closest("li")!;
    await user.click(within(ana).getByRole("button", { name: "Deny" }));
    expect(await screen.findByText("Ana's request was denied.")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({ approve: false, role_id: null });

    const bo = screen.getByText("Bo").closest("li")!;
    await user.click(within(bo).getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Already decided")).toBeInTheDocument();
    fetchMock.mockImplementation(notJson);
    await user.click(within(bo).getByRole("button", { name: "Approve" }));
    expect(await screen.findByText("Could not save the decision.")).toBeInTheDocument();
  });
});

const rule = (over: Partial<DecisionRule>): DecisionRule => ({
  id: "d",
  name: "Default",
  priority: 0,
  is_default: true,
  specificity: 0,
  match_category: null,
  match_label: null,
  match_group: null,
  match_req_type: null,
  match_protected: null,
  owner: { kind: "role", id: "r-own", name: "Owner" },
  required_reviewers: [],
  optional_reviewers: [],
  ...over,
});

describe("DecisionRulesTab (US-57)", () => {
  it("describes every kind of match", () => {
    expect(describeMatch(rule({}))).toBe("Everything else");
    expect(
      describeMatch(
        rule({ match_protected: false, match_category: "Conflicting", match_label: "ux", match_group: "Ops", match_req_type: "non_functional" }),
      ),
    ).toBe("Not protected · category Conflicting · label ux · group Ops · type non-functional");
  });

  const base = {
    ...perms(["project.manage"]),
    "GET /api/v1/projects/p1/decision-rules": [
      rule({ id: "r1", name: "Security", is_default: false, match_protected: true, required_reviewers: [{ kind: "role", id: "x", name: "QA" }] }),
      rule({}),
    ],
    "GET /api/v1/workspaces/w1/roles": ROLES,
    "GET /api/v1/workspaces/w1/members": [member("u-riya", "Riya")],
  };

  it("deletes a rule and reports a failed delete", async () => {
    const { fetchMock } = mockApi({ ...base, "DELETE /api/v1/decision-rules/r1": err(409, "In use") });
    const { user } = renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Delete rule Security" }));
    expect(await screen.findByText("In use")).toBeInTheDocument();
    fetchMock.mockImplementation(notJson);
    await user.click(screen.getByRole("button", { name: "Delete rule Security" }));
    expect(await screen.findByText("Could not delete")).toBeInTheDocument();
  });

  it("deletes a rule and reloads the list", async () => {
    const { calls } = mockApi({ ...base, "DELETE /api/v1/decision-rules/r1": [204, null] });
    const { user } = renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    await user.click(await screen.findByRole("button", { name: "Delete rule Security" }));
    await waitFor(() =>
      expect(calls.filter((c) => c.path === "/api/v1/projects/p1/decision-rules")).toHaveLength(2),
    );
  });

  it("adds a rule decided by a role on a stakeholder group", async () => {
    const { calls } = mockApi({ ...base, "POST /api/v1/projects/p1/decision-rules": [201, rule({ id: "n" })] });
    const { user } = renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    const form = await screen.findByRole("form", { name: "Add a decision rule" });
    await user.type(within(form).getByLabelText("Name"), " Ops ");
    await user.type(within(form).getByLabelText("is"), " Ops ");
    await screen.findByRole("option", { name: "Developer" });
    await user.selectOptions(within(form).getByLabelText("Who"), "r-dev");
    await user.click(within(form).getByRole("button", { name: "Add rule" }));
    expect(await screen.findByText("Rule Ops added")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({
      name: "Ops",
      owner_kind: "role",
      owner_id: "r-dev",
      match_group: "Ops",
    });
    expect(within(form).getByLabelText("Name")).toHaveValue("");
  });

  it("adds a protected rule for a person and for the requirement owner, and reports failures", async () => {
    const { calls, fetchMock } = mockApi({
      ...base,
      "POST /api/v1/projects/p1/decision-rules": err(422, "Too broad"),
    });
    const { user } = renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    const form = await screen.findByRole("form", { name: "Add a decision rule" });
    await user.type(within(form).getByLabelText("Name"), "Prot");
    await user.selectOptions(within(form).getByLabelText("When"), "match_protected");
    await user.selectOptions(within(form).getByLabelText("is"), "false");
    await user.selectOptions(within(form).getByLabelText("Decides"), "user");
    await screen.findByRole("option", { name: "Riya" });
    await user.selectOptions(within(form).getByLabelText("Who"), "u-riya");
    await user.click(within(form).getByRole("button", { name: "Add rule" }));
    expect(await screen.findByText("Too broad")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({
      name: "Prot",
      owner_kind: "user",
      owner_id: "u-riya",
      match_protected: false,
    });

    await user.selectOptions(within(form).getByLabelText("Decides"), "requirement_owner");
    expect(within(form).queryByLabelText("Who")).not.toBeInTheDocument();
    fetchMock.mockImplementation(notJson);
    await user.click(within(form).getByRole("button", { name: "Add rule" }));
    expect(await screen.findByText("Could not add the rule")).toBeInTheDocument();
    const last = fetchMock.mock.calls[fetchMock.mock.calls.length - 1][1]!;
    expect(JSON.parse(String(last.body))).toMatchObject({ owner_kind: "requirement_owner", owner_id: null });
  });

  it("sends no owner when none is chosen and a protected rule defaults to yes", () => {
    const { calls } = mockApi({ ...base });
    renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    return screen.findByRole("form", { name: "Add a decision rule" }).then(async (form) => {
      fireEvent.change(within(form).getByLabelText("When"), { target: { value: "match_protected" } });
      fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "P" } });
      fireEvent.submit(form);
      await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
      expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({
        name: "P",
        owner_kind: "role",
        owner_id: null,
        match_protected: true,
      });
    });
  });

  it("lists rules read-only for other members, with no owner choices before people load", async () => {
    mockApi({ ...perms([]), "GET /api/v1/projects/p1/decision-rules": base["GET /api/v1/projects/p1/decision-rules"] });
    renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    expect(await screen.findByText("Security")).toBeInTheDocument();
    expect(screen.getByText("QA")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Actions" })).not.toBeInTheDocument();
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("offers no owners before roles or members load", async () => {
    mockApi({ ...perms(["project.manage"]), "GET /api/v1/projects/p1/decision-rules": [] });
    const { user } = renderWithProviders(<DecisionRulesTab workspaceId="w1" projectId="p1" />);
    const form = await screen.findByRole("form", { name: "Add a decision rule" });
    expect(within(within(form).getByLabelText("Who")).getAllByRole("option")).toHaveLength(1);
    await user.selectOptions(within(form).getByLabelText("Decides"), "user");
    expect(within(within(form).getByLabelText("Who")).getAllByRole("option")).toHaveLength(1);
  });
});

describe("ProjectSettings (US-06, US-57)", () => {
  const route = { route: "/w/w1/p/p1/settings", path: "/w/:workspaceId/p/:projectId/settings" };
  const project = { id: "p1", similarity_threshold: 0.75, confidence_threshold: 0.5 };
  const preview = (above: unknown[], below: unknown[], truncated = false) => ({
    similarity: { threshold: 0.75, current: 0.75, pairs_above: 2, pairs_compared: 10, above, below, truncated },
    confidence: { threshold: 0.5, current: 0.5, confident: 4, low_confidence: 1 },
  });

  it("shows only decision rules to a member who cannot manage the project", async () => {
    mockApi({ ...perms([]), "GET /api/v1/projects/p1/decision-rules": [] });
    renderWithProviders(<ProjectSettings />, route);
    expect(await screen.findByRole("tab", { name: "Decision rules" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("tab", { name: "Thresholds" })).not.toBeInTheDocument();
  });

  it("opens on decision rules when asked, and switches to thresholds", async () => {
    mockApi({
      ...perms(["project.manage"]),
      "GET /api/v1/projects/p1/decision-rules": [],
      "GET /api/v1/projects/p1": project,
      "GET /api/v1/projects/p1/thresholds/preview": preview([], []),
    });
    const { user } = renderWithProviders(<ProjectSettings tab="decision-rules" />, route);
    await user.click(await screen.findByRole("tab", { name: "Thresholds" }));
    expect(await screen.findByLabelText(/Similarity threshold/)).toBeInTheDocument();
  });

  it("labels examples by who found them, and reports failed saves and re-analyses", async () => {
    const pair = (finding: string | null, found_by: string | null) => ({
      a_label: null,
      b_label: "R-2",
      similarity: 0.8,
      finding,
      found_by,
    });
    const { fetchMock } = mockApi({
      ...perms(["project.manage"]),
      "GET /api/v1/projects/p1": project,
      "GET /api/v1/projects/p1/thresholds/preview": preview(
        [pair("Conflicting", "rule"), pair("Duplicate", "person"), pair("Ambiguous", "ai"), pair(null, null), { ...pair(null, null), a_label: "R-1", b_label: null }],
        [],
        true,
      ),
      "PATCH /api/v1/projects/p1": err(403, "Managers only"),
      "POST /api/v1/projects/p1/reanalyse": err(429, "Budget used up"),
    });
    const { user } = renderWithProviders(<ProjectSettings />, route);
    await screen.findByText("Just above — compared");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "? · R-2 80% alike — Conflicting (Rule)",
      "? · R-2 80% alike — Duplicate (Person)",
      "? · R-2 80% alike — Ambiguous (AI)",
      "? · R-2 80% alike",
      "R-1 · ? 80% alike",
    ]);
    expect(screen.getByText("None")).toBeInTheDocument();
    expect(screen.getByText("Large project: the first 500 requirements.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Confidence threshold/), { target: { value: "0.6" } });
    await user.click(screen.getByRole("button", { name: "Save thresholds" }));
    expect(await screen.findByText("Managers only")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Re-analyse the project" }));
    expect(await screen.findByText("Budget used up")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method ? notJson() : new Response(JSON.stringify(project), { status: 200 }),
    );
    await user.click(screen.getByRole("button", { name: "Save thresholds" }));
    expect(await screen.findByText("Could not save")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Re-analyse the project" }));
    expect(await screen.findByText("Could not re-analyse")).toBeInTheDocument();
  });

  it("uses default thresholds before the project loads and queues one item", async () => {
    mockApi({
      ...perms(["project.manage"]),
      "POST /api/v1/projects/p1/reanalyse": { queued: 1 },
    });
    const { user } = renderWithProviders(<ProjectSettings />, route);
    expect(await screen.findByText("0.75")).toBeInTheDocument();
    expect(screen.getByText("0.50")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save thresholds" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Re-analyse the project" }));
    expect(await screen.findByText("Re-analysis queued for 1 item")).toBeInTheDocument();
  });
});
