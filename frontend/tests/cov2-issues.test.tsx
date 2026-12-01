// Coverage for issues and raised concerns (US-52, US-56): the list's filters and pages, opening an
// issue, raising a concern, and one issue's people, status and discussion.
import { afterEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import type { RequirementRead } from "../src/api/types";
import type { Issue } from "../src/features/issues/api";
import { IssueList } from "../src/features/issues/IssueList";
import { IssuePage } from "../src/features/issues/IssuePage";
import { RaiseConcernDialog } from "../src/features/issues/RaiseConcernDialog";
import { myPermissions, page } from "./cov2-fixtures";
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

const issue = (overrides: Partial<Issue> = {}): Issue => ({
  id: "i1",
  project_id: "p1",
  number: 3,
  key: "ISS-3",
  title: "Timeouts disagree",
  body: "",
  status: "open",
  close_reason: null,
  auto: false,
  finding_id: null,
  author: { id: "u1", full_name: "Riya" },
  labels: [],
  assignees: [],
  requirements: [{ id: "r1", label: "REQ-001", state: "Under_Review", owner_id: null }],
  comment_count: 0,
  created_at: "2026-11-01T10:00:00Z",
  updated_at: "2026-11-01T10:00:00Z",
  closed_at: null,
  closed_by: null,
  ...overrides,
});

const requirement = (id: string, overrides: Partial<RequirementRead> = {}): RequirementRead => ({
  requirement_id: id,
  project_id: "p1",
  document_id: "d1",
  source_req_id: `REQ-${id}`,
  body: `Body ${id}`,
  location: null,
  order_index: 0,
  stakeholder_group: null,
  is_protected: false,
  current_version: 1,
  state: "Proposed",
  origin: "document",
  owner_id: null,
  owner_name: null,
  section_heading: null,
  needs_review: false,
  review_reasons: [],
  ...overrides,
});
const REQUIREMENTS = page([
  requirement("1"),
  requirement("2", { source_req_id: null, body: "x".repeat(80) }),
]);

const LIST = { route: "/w/w1/p/p1/issues", path: "/w/:workspaceId/p/:projectId/issues" };

describe("IssueList", () => {
  it("lists closed issues from a dashboard link, filters and pages", async () => {
    const { calls } = mockApi({
      ...SESSION,
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/issues": {
        ...page([
          issue({
            status: "closed",
            close_reason: "manual",
            labels: ["rule", "ux"],
            assignees: [{ id: "u2", full_name: "Meera" }],
            comment_count: 1,
            requirements: [{ id: "r1", label: null, state: "Approved", owner_id: null }],
          }),
          issue({ id: "i2", labels: ["concern"], comment_count: 3 }),
          issue({ id: "i3", auto: true }),
        ]),
        total: 60,
      },
    });
    const { user } = renderWithProviders(<IssueList />, {
      route: "/w/w1/p/p1/issues?status=closed",
      path: LIST.path,
      restoreSession: true,
    });
    expect(screen.getByRole("button", { name: "Closed" })).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByText(/— · assigned to Meera · 1 comment · closed by hand/)).toBeInTheDocument();
    expect(screen.getByText(/· 3 comments/)).toBeInTheDocument();
    expect(screen.getByTitle("Found by a rule check")).toBeInTheDocument();
    expect(screen.getByTitle("Raised by a person")).toBeInTheDocument();
    expect(screen.getByText("ux")).toBeInTheDocument();

    const pages = screen.getByRole("navigation", { name: "Pages" });
    await user.click(within(pages).getByRole("button", { name: "Next" }));
    expect(await within(pages).findByText("26–50 of 60")).toBeInTheDocument();
    await user.click(within(pages).getByRole("button", { name: "Previous" }));
    expect(await within(pages).findByText("1–25 of 60")).toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: "Label" }), " UX");
    await waitFor(() => expect(calls.some((c) => c.path.includes("label=ux"))).toBe(true));
    await user.click(screen.getByRole("button", { name: "Assigned to me" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("assignee=u-me"))).toBe(true));
  });

  it("says when issues could not be loaded", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/issues": [500, { error: { code: "boom", message: "x" } }],
    });
    renderWithProviders(<IssueList />, LIST);
    expect(await screen.findByRole("alert")).toHaveTextContent("The issues could not be loaded.");
  });

  it("opens a new issue about chosen requirements and goes to it", async () => {
    const { calls } = mockApi({
      "GET /api/v1/me/permissions": myPermissions(["issue.open"]),
      "GET /api/v1/projects/p1/issues": page([]),
      "GET /api/v1/projects/p1/requirements": REQUIREMENTS,
      "POST /api/v1/projects/p1/issues": issue({ id: "i9", key: "ISS-9" }),
    });
    const { user } = renderWithProviders(
      <Routes>
        <Route path={LIST.path} element={<IssueList />} />
        <Route path="/w/:workspaceId/p/:projectId/issues/:issueId" element={<p>issue page</p>} />
      </Routes>,
      { route: LIST.route },
    );
    await user.click(await screen.findByRole("button", { name: "New issue" }));
    const drawer = screen.getByRole("dialog", { name: "New issue" });
    await user.click(within(drawer).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "New issue" }));
    const form = screen.getByRole("dialog", { name: "New issue" });
    await user.type(within(form).getByRole("textbox", { name: "Title" }), " Session timeouts ");
    const picker = within(form).getByRole("listbox", { name: "Requirements it is about" });
    expect(await within(picker).findByRole("option", { name: `Unnumbered — ${"x".repeat(59)}…` })).toBeInTheDocument();
    await user.selectOptions(picker, ["1"]);
    await user.type(within(form).getByRole("textbox", { name: "Description" }), "They differ");
    await user.type(within(form).getByRole("textbox", { name: /Labels/ }), "ux, , auth");
    await user.click(within(form).getByRole("button", { name: "Open issue" }));
    expect(await screen.findByText("issue page")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      title: "Session timeouts",
      body: "They differ",
      requirement_ids: ["1"],
      labels: ["ux", "auth"],
    });
  });

  it("reports a refused or unreadable new issue", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/me/permissions": myPermissions(["issue.open"]),
      "GET /api/v1/projects/p1/issues": page([]),
      "GET /api/v1/projects/p1/requirements": REQUIREMENTS,
      "POST /api/v1/projects/p1/issues": [422, { error: { code: "invalid", message: "Pick a requirement" } }],
    });
    const { user } = renderWithProviders(<IssueList />, LIST);
    await user.click(await screen.findByRole("button", { name: "New issue" }));
    const form = screen.getByRole("dialog", { name: "New issue" });
    await user.type(within(form).getByRole("textbox", { name: "Title" }), "Session timeouts");
    await user.selectOptions(await within(form).findByRole("listbox"), ["1"]);
    await user.click(within(form).getByRole("button", { name: "Open issue" }));
    expect(await screen.findByText("Pick a requirement")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Response("garbled", { status: 200 }) : new Response(JSON.stringify(REQUIREMENTS)),
    );
    await user.click(within(form).getByRole("button", { name: "Open issue" }));
    expect(await screen.findByText("Could not open it")).toBeInTheDocument();
  });

  it("raises a concern from the list and goes to its issue", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions(["issue.open"]),
      "GET /api/v1/projects/p1/issues": page([]),
      "GET /api/v1/projects/p1/requirements": REQUIREMENTS,
      "POST /api/v1/projects/p1/concerns": { issue_id: "i7", issue_key: "ISS-7", ai_miss: true },
    });
    const { user } = renderWithProviders(
      <Routes>
        <Route path={LIST.path} element={<IssueList />} />
        <Route path="/w/:workspaceId/p/:projectId/issues/:issueId" element={<p>issue page</p>} />
      </Routes>,
      { route: LIST.route },
    );
    await user.click(await screen.findByRole("button", { name: "Raise a concern" }));
    const dialog = screen.getByRole("dialog", { name: "Raise a concern" });
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Raise a concern" }));
    const form = screen.getByRole("dialog", { name: "Raise a concern" });
    await user.selectOptions(within(form).getByRole("combobox", { name: "What is wrong?" }), "Ambiguous");
    await user.selectOptions(await within(form).findByRole("combobox", { name: "Requirement" }), "1");
    await user.type(within(form).getByRole("textbox", { name: "Explain it" }), "Promptly is not measurable.");
    await user.click(within(form).getByRole("button", { name: "Raise concern" }));
    expect(await screen.findByText("ISS-7 opened — the analysis had not reported this")).toBeInTheDocument();
    expect(screen.getByText("issue page")).toBeInTheDocument();
  });
});

describe("RaiseConcernDialog", () => {
  it("raises a pair concern with a reference and severity, and reports failures", async () => {
    const onRaised = vi.fn();
    const onClose = vi.fn();
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/projects/p1/requirements": REQUIREMENTS,
      "POST /api/v1/projects/p1/concerns": [409, { error: { code: "dup", message: "Already raised" } }],
    });
    const { user } = renderWithProviders(
      <RaiseConcernDialog open onClose={onClose} projectId="p1" requirementId="1" onRaised={onRaised} />,
    );
    const form = screen.getByRole("dialog", { name: "Raise a concern" });
    expect(within(form).getByRole("button", { name: "Raise concern" })).toBeDisabled();
    const { fireEvent } = await import("@testing-library/react");
    fireEvent.submit(within(form).getByRole("button", { name: "Raise concern" }).closest("form") as HTMLFormElement);
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    const second = within(form).getByRole("combobox", { name: "Second requirement" });
    expect(await within(second).findByRole("option", { name: /^Unnumbered/ })).toBeInTheDocument();
    expect(within(second).queryByRole("option", { name: /^REQ-1/ })).not.toBeInTheDocument();
    await user.selectOptions(second, "2");
    await user.type(within(form).getByRole("textbox", { name: "Explain it" }), "They contradict each other.");
    await user.type(within(form).getByRole("textbox", { name: /What it is based on/ }), " Contract §7 ");
    await user.selectOptions(within(form).getByRole("combobox", { name: "Severity" }), "high");
    await user.click(within(form).getByRole("button", { name: "Raise concern" }));
    expect(await screen.findByText("Already raised")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      category: "Conflicting",
      requirement_ids: ["1", "2"],
      explanation: "They contradict each other.",
      external_ref: "Contract §7",
      severity: "high",
    });

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Response("garbled", { status: 200 }) : new Response(JSON.stringify(REQUIREMENTS)),
    );
    await user.click(within(form).getByRole("button", { name: "Raise concern" }));
    expect(await screen.findByText("Could not raise it")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response(JSON.stringify({ issue_id: "i8", issue_key: "ISS-8", ai_miss: false }))
        : new Response(JSON.stringify(REQUIREMENTS)),
    );
    await user.click(within(form).getByRole("button", { name: "Raise concern" }));
    expect(await screen.findByText("ISS-8 opened")).toBeInTheDocument();
    expect(onRaised).toHaveBeenCalledWith(expect.objectContaining({ issue_id: "i8" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("works without a callback for the raised concern", async () => {
    mockApi({
      "GET /api/v1/projects/p1/requirements": REQUIREMENTS,
      "POST /api/v1/projects/p1/concerns": { issue_id: "i8", issue_key: "ISS-8", ai_miss: false },
    });
    const onClose = vi.fn();
    const { user } = renderWithProviders(<RaiseConcernDialog open onClose={onClose} projectId="p1" />);
    const form = screen.getByRole("dialog", { name: "Raise a concern" });
    await user.selectOptions(within(form).getByRole("combobox", { name: "What is wrong?" }), "Incomplete");
    await user.selectOptions(await within(form).findByRole("combobox", { name: "Requirement" }), "2");
    await user.type(within(form).getByRole("textbox", { name: "Explain it" }), "No timeout value given.");
    await user.click(within(form).getByRole("button", { name: "Raise concern" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });
});

describe("IssuePage", () => {
  const PAGE = { route: "/w/w1/p/p1/issues/i1", path: "/w/:workspaceId/p/:projectId/issues/:issueId" };

  it("says when no issue is named", () => {
    mockApi({});
    renderWithProviders(<IssuePage />, { route: "/w/w1/p/p1/issues", path: "/w/:workspaceId/p/:projectId/issues" });
    expect(screen.getByRole("alert")).toHaveTextContent("This issue could not be loaded.");
  });

  it("shows an automatic, closed issue and reopens it", async () => {
    const closed = issue({
      author: null,
      auto: true,
      status: "closed",
      close_reason: "finding_resolved",
      requirements: [{ id: "r1", label: null, state: "Approved", owner_id: null }],
    });
    mockApi({
      "GET /api/v1/issues/i1": closed,
      "GET /api/v1/me/permissions": myPermissions(["issue.open", "rcr.open"]),
      "GET /api/v1/issues/i1/comments": [
        { id: "c1", author: null, body: "Which value applies?", created_at: "2026-11-01T10:00:00Z" },
        { id: "c2", author: { id: "u1", full_name: "Riya" }, body: "The shorter one.", created_at: "2026-11-01T11:00:00Z" },
      ],
      "PATCH /api/v1/issues/i1": { ...closed, status: "open" },
    });
    const { user } = renderWithProviders(<IssuePage />, PAGE);
    expect(await screen.findByText(/Opened automatically/)).toBeInTheDocument();
    expect(screen.getByText(/Closed: its finding was resolved/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Unnumbered" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Propose change" })).not.toBeInTheDocument();
    expect(await screen.findByText("RCD")).toBeInTheDocument();
    expect(screen.getByText("The shorter one.")).toBeInTheDocument();
    expect(screen.getByText("nobody")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Reopen issue" }));
    expect(await screen.findByText("ISS-3 reopened")).toBeInTheDocument();
  });

  it("closes an issue, edits people and reports failures", async () => {
    const { fetchMock, calls } = mockApi({
      "GET /api/v1/issues/i1": issue({ labels: ["ux"], assignees: [{ id: "u2", full_name: "Meera" }] }),
      "GET /api/v1/me/permissions": myPermissions(["issue.open", "issue.manage"]),
      "GET /api/v1/issues/i1/comments": [],
      "PATCH /api/v1/issues/i1": issue({ status: "closed" }),
      "POST /api/v1/issues/i1/comments": [403, { error: { code: "forbidden", message: "Comments are closed" } }],
    });
    const { user } = renderWithProviders(<IssuePage />, PAGE);
    const answer = fetchMock.getMockImplementation() as NonNullable<ReturnType<typeof fetchMock.getMockImplementation>>;
    let refused = false;
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PATCH" && !refused) {
        refused = true;
        return new Response(JSON.stringify({ error: { code: "stale", message: "Someone else closed it" } }), { status: 409 });
      }
      return answer(input, init);
    });
    await user.click(await screen.findByRole("button", { name: "Close issue" }));
    expect(await screen.findByText("Someone else closed it")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Close issue" }));
    expect(await screen.findByText("ISS-3 closed")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit labels and assignees" }));
    const form = screen.getByRole("form", { name: "Edit labels and assignees" });
    expect(within(form).getByRole("listbox", { name: "Assignees" }).children).toHaveLength(0);
    await user.click(within(form).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form", { name: "Edit labels and assignees" })).not.toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: "Comment" }), "Agreed");
    await user.click(screen.getByRole("button", { name: "Comment" }));
    expect(await screen.findByText("Comments are closed")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method) return new Response("garbled", { status: 200 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/comments")) return new Response("[]");
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["issue.open", "issue.manage"])));
      return new Response(JSON.stringify(issue()));
    });
    await user.click(screen.getByRole("button", { name: "Comment" }));
    expect(await screen.findByText("Could not post it")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Close issue|Reopen issue/ }));
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PATCH")).toBe(true);
  });
});
