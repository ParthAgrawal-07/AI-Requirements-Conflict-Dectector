// Coverage for the requirements screen (US-01, US-03, US-04, US-12, US-36, US-42): the table's
// filters, pages, empty and failed states, version history, ownership requests and the timeline.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RequirementRead } from "../src/api/types";
import type { TimelineEntry } from "../src/features/requirements/Timeline";
import { OwnershipRequestDialog } from "../src/features/requirements/OwnershipRequestDialog";
import { RequirementsPage } from "../src/features/requirements/RequirementsPage";
import { RequirementsTable } from "../src/features/requirements/RequirementsTable";
import { Timeline } from "../src/features/requirements/Timeline";
import { VersionHistory } from "../src/features/requirements/VersionHistory";
import { myPermissions, page } from "./cov2-fixtures";
import { act, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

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

const req = (id: string, overrides: Partial<RequirementRead> = {}): RequirementRead => ({
  requirement_id: id,
  project_id: "p1",
  document_id: "d1",
  source_req_id: `REQ-${id}`,
  body: `Body of ${id}`,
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

const at = { route: "/w/w1/p/p1/requirements", path: "/w/:workspaceId/p/:projectId/requirements" };

describe("RequirementsTable", () => {
  it("filters by state, owner, origin and search, and resets to the first page", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = mockApi({
      ...SESSION,
      "GET /api/v1/projects/p1/requirements": { items: [req("1", { state: "Approved", current_version: 3 })], total: 120, limit: 50, offset: 0 },
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/workspaces/w1/members": [],
    });
    const { user } = renderWithProviders(<RequirementsTable projectId="p1" />, {
      route: "/w/w1/p/p1/requirements?state=Approved",
      path: at.path,
      restoreSession: true,
    });
    expect(await screen.findByText("Approved v3")).toBeInTheDocument();
    // Let the search debounce of the first render settle, or it resets the page under the clicks.
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.getByRole("button", { name: "Approved" })).toHaveAttribute("aria-pressed", "true");
    expect(calls.some((c) => c.path.includes("state=Approved"))).toBe(true);

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Showing 51–100 of 120")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(await screen.findByText("Showing 1–50 of 120")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next" }));
    await user.selectOptions(screen.getByLabelText("Origin"), "post");
    expect(await screen.findByText("Showing 1–50 of 120")).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.path.includes("origin=post"))).toBe(true));
    await user.selectOptions(screen.getByLabelText("Origin"), "");

    await user.click(screen.getByRole("button", { name: "Mine" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("owner=u-me"))).toBe(true));

    await user.type(screen.getByLabelText("Search requirements"), "  login ");
    await waitFor(() => expect(calls.some((c) => c.path.includes("q=login"))).toBe(true));
  });

  it("opens the list filtered to proposed from a dashboard link", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/requirements": page([]),
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    renderWithProviders(<RequirementsTable projectId="p1" />, {
      route: "/w/w1/p/p1/requirements?state=Proposed",
      path: at.path,
    });
    expect(await screen.findByText("No requirements match these filters.")).toBeInTheDocument();
    expect(calls.some((c) => c.path.includes("state=Proposed"))).toBe(true);
  });

  it("says why the list is empty or failed", async () => {
    mockApi({
      "GET /api/v1/projects/p1/requirements": [500, { error: { code: "boom", message: "Database down" } }],
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    const first = renderWithProviders(<RequirementsTable projectId="p1" />, at);
    expect(screen.getByText("Loading requirements…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load requirements: Database down");
    first.unmount();

    mockApi({
      "GET /api/v1/projects/p1/requirements": page([]),
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    const second = renderWithProviders(<RequirementsTable projectId="p1" extractionFailed />, at);
    expect(await screen.findByRole("status")).toHaveTextContent(/Extraction failed/);
    second.unmount();

    renderWithProviders(<RequirementsTable projectId="p1" />, at);
    expect(await screen.findByText(/No requirements yet\. Upload an SRS/)).toBeInTheDocument();
  });

  it("shows protected rows, extraction checks, origins and groups, and opens history and ownership", async () => {
    const unnumbered = req("2", {
      source_req_id: null,
      is_protected: true,
      needs_review: true,
      review_reasons: ["Split across pages."],
      origin: "change_request",
      stakeholder_group: "Ops",
      owner_name: "Riya",
    });
    mockApi({
      "GET /api/v1/projects/p1/requirements": page([req("1"), unnumbered]),
      "GET /api/v1/me/permissions": myPermissions(["req.propose"]),
      "GET /api/v1/workspaces/w1/members": [],
      "GET /api/v1/requirements/2/versions": [],
      "GET /api/v1/requirements/2/ownership-requests": [],
    });
    const { user } = renderWithProviders(<RequirementsTable projectId="p1" />, at);
    const table = await screen.findByRole("table");
    expect(within(table).getByLabelText("Protected")).toBeInTheDocument();
    expect(within(table).getByTitle("Split across pages.")).toHaveTextContent("Check extraction");
    expect(within(table).getByText("Change request")).toBeInTheDocument();
    expect(within(table).getByText("Ops")).toBeInTheDocument();

    await user.click(within(table).getByRole("button", { name: "History of this requirement" }));
    const history = screen.getByRole("dialog", { name: "History of requirement" });
    expect(await within(history).findByText("No versions recorded yet.")).toBeInTheDocument();
    await user.click(within(history).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(within(table).getByRole("button", { name: "Ownership of this requirement" }));
    const ownership = screen.getByRole("dialog", { name: "Ownership of this requirement" });
    await user.click(within(ownership).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps the ownership dialog on a row that left the page, and closes history for another project", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/projects/p1/requirements": { ...page([req("1")]), total: 120 },
      "GET /api/v1/projects/p2/requirements": page([req("9", { project_id: "p2" })]),
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/requirements/1/versions": [],
      "GET /api/v1/requirements/1/ownership-requests": [],
    });
    const { user, rerender } = renderWithProviders(<RequirementsTable projectId="p1" />, at);
    await user.click(await screen.findByRole("button", { name: "History of REQ-1" }));
    expect(screen.getByRole("dialog", { name: "History of REQ-1" })).toBeInTheDocument();
    rerender(<RequirementsTable projectId="p2" />);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    rerender(<RequirementsTable projectId="p1" />);

    await user.click(await screen.findByRole("button", { name: "Ownership of REQ-1" }));
    fetchMock.mockImplementation(async (input: RequestInfo | URL) =>
      String(input).includes("/projects/p1/requirements")
        ? new Response(JSON.stringify({ ...page([req("5")]), total: 120 }))
        : new Response("[]"),
    );
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("REQ-5")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ownership of REQ-1" })).toBeInTheDocument();
  });
});

describe("RequirementsPage", () => {
  const doc = (id: string, status: string) => ({
    document_id: id,
    project_id: "p1",
    filename: `${id}.pdf`,
    format: "pdf",
    size_bytes: 10,
    status,
    progress_percent: 0,
    error_message: status === "failed" ? "Unreadable PDF" : null,
    requirement_count: 0,
    import_mode: "replace",
    stakeholder_group: null,
    uploaded_by: "u1",
    uploaded_at: "2026-11-01T00:00:00Z",
  });

  it("lists failed uploads and lets a manager upload", async () => {
    mockApi({
      "GET /api/v1/projects/p1": { id: "p1", name: "RCD" },
      "GET /api/v1/projects/p1/documents": page([doc("d1", "failed")]),
      "GET /api/v1/projects/p1/requirements": page([]),
      "GET /api/v1/me/permissions": myPermissions(["baseline.manage"]),
    });
    const { user } = renderWithProviders(<RequirementsPage />, at);
    expect(await screen.findByRole("region", { name: "Failed uploads" })).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent(/Extraction failed/);
    await user.click(await screen.findByRole("button", { name: "Upload SRS" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getAllByRole("button", { name: /Close|Cancel/ })[0]);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

describe("VersionHistory", () => {
  it("reads nothing without a requirement", () => {
    const { calls } = mockApi({});
    renderWithProviders(<VersionHistory requirementId="" />);
    expect(screen.getByText("No versions recorded yet.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("shows loading and a failed read", async () => {
    mockApi({ "GET /api/v1/requirements/r1/versions": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<VersionHistory requirementId="r1" />);
    expect(screen.getByText("Loading history…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The history could not be loaded.");
  });
});

describe("OwnershipRequestDialog", () => {
  const request = (id: string, requester: string, note: string | null) => ({
    id,
    requirement_id: "r1",
    requester_id: requester,
    status: "pending",
    note,
    decided_by: null,
    decided_at: null,
    created_at: "2026-11-01T00:00:00Z",
  });

  it("says the member's own request is waiting, and names unknown requesters", async () => {
    mockApi({
      ...SESSION,
      "GET /api/v1/requirements/r1/ownership-requests": [request("o1", "u-me", null), request("o2", "u-x", "I wrote it")],
    });
    renderWithProviders(
      <OwnershipRequestDialog
        open
        onClose={() => undefined}
        projectId="p1"
        requirement={req("r1", { source_req_id: null })}
        canRequest
        canManage={false}
        names={new Map([["u-me", "Me"]])}
      />,
      { restoreSession: true },
    );
    expect(await screen.findByText("Your request is waiting for the owner or a manager.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ownership of this requirement" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Request ownership" })).not.toBeInTheDocument();
    const pending = screen.getByRole("region", { name: "Pending requests" });
    expect(within(pending).getByText("A member")).toBeInTheDocument();
    expect(within(pending).getByText(/— I wrote it/)).toBeInTheDocument();
    expect(within(pending).queryByRole("button", { name: "Accept" })).not.toBeInTheDocument();
  });

  it("declines a request and reports failed decisions and requests", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/requirements/r1/ownership-requests": [request("o2", "u-x", null)],
      "POST /api/v1/ownership-requests/o2/decision": [409, { error: { code: "gone", message: "Already decided" } }],
      "POST /api/v1/requirements/r1/ownership-requests": [409, { error: { code: "dup", message: "Already asked" } }],
    });
    const { user } = renderWithProviders(
      <OwnershipRequestDialog
        open
        onClose={() => undefined}
        projectId="p1"
        requirement={req("r1")}
        canRequest
        canManage
        names={new Map()}
      />,
    );
    await user.click(await screen.findByRole("button", { name: "Decline" }));
    expect(await screen.findByText("Already decided")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.path.includes("decision"))?.body))).toMatchObject({ accept: false });

    await user.click(screen.getByRole("button", { name: "Request ownership" }));
    expect(await screen.findByText("Already asked")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response("garbled", { status: 200 })
        : new Response(JSON.stringify([request("o2", "u-x", null)])),
    );
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
  });
});

describe("Timeline", () => {
  const entry = (kind: TimelineEntry["kind"], link: TimelineEntry["link_type"], id: string | null): TimelineEntry => ({
    at: "2026-11-01T10:00:00Z",
    kind,
    title: `${kind} ${link ?? "none"}`,
    actor_id: null,
    actor_name: null,
    link_type: link,
    link_id: id,
    detail: null,
  });

  it("links each entry to its detail and filters by kind", async () => {
    const { calls } = mockApi({
      "GET /api/v1/requirements/r1/timeline": {
        requirement_id: "r1",
        label: "REQ-1",
        kinds: ["issue", "merge"],
        entries: [
          entry("issue", "issue", "i1"),
          entry("change_request", "change_request", "cr1"),
          entry("baseline", "baseline", "b1"),
          entry("state", "requirement", "r1"),
          entry("analysis", "run", "run1"),
          entry("comment", null, null),
        ],
      },
    });
    const { user } = renderWithProviders(<Timeline requirementId="r1" />, {
      route: "/w/w1/p/p1/map",
      path: "/w/:workspaceId/p/:projectId/map",
    });
    expect(await screen.findByRole("link", { name: "issue issue" })).toHaveAttribute("href", "/w/w1/p/p1/issues/i1");
    expect(screen.getByRole("link", { name: "change_request change_request" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/changes/cr1",
    );
    expect(screen.getByRole("link", { name: "baseline baseline" })).toHaveAttribute("href", "/w/w1/p/p1/baselines");
    expect(screen.getByRole("link", { name: "state requirement" })).toHaveAttribute("href", "/w/w1/p/p1/map?focus=r1");
    expect(screen.getByText("analysis run")).not.toHaveAttribute("href");
    expect(screen.queryByRole("link", { name: "comment none" })).not.toBeInTheDocument();

    const kind = screen.getByRole("combobox", { name: "Show" });
    expect(within(kind).getAllByRole("option")).toHaveLength(3);
    await user.selectOptions(kind, "merge");
    await waitFor(() => expect(calls.some((c) => c.path.includes("kind=merge"))).toBe(true));
  });

  it("says when there is nothing yet", async () => {
    mockApi({
      "GET /api/v1/requirements/r1/timeline": { requirement_id: "r1", label: null, kinds: [], entries: [] },
    });
    renderWithProviders(<Timeline requirementId="r1" />);
    expect(await screen.findByText("Nothing yet.")).toBeInTheDocument();
  });

  it("offers every kind before the first answer, and reports a failed read", async () => {
    mockApi({ "GET /api/v1/requirements/r1/timeline": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<Timeline requirementId="r1" />);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(within(screen.getByRole("combobox", { name: "Show" })).getAllByRole("option")).toHaveLength(16);
    expect(await screen.findByRole("alert")).toHaveTextContent("The timeline could not be loaded.");
  });
});
