// Coverage for the compliance screens (US-18, FR-21, FR-36, NFR-13): the queue's loading, empty and
// failed states, sign-off wording, audit-trail export, and marking or unmarking protection.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ComplianceQueue } from "../src/features/compliance/ComplianceQueue";
import { ProtectedBadge } from "../src/features/compliance/ProtectedBadge";
import { ProtectionControl } from "../src/features/compliance/ProtectionControl";
import { myPermissions } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

beforeEach(() => {
  vi.stubGlobal(
    "URL",
    Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() }),
  );
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const at = { route: "/w/w1/p/p1/compliance", path: "/w/:workspaceId/p/:projectId/compliance" };

const signoff = {
  kind: "signoff",
  id: "s1",
  requirement_ids: [],
  labels: [],
  title: "Sign off REQ-020",
  status: "approved",
  since: "2027-01-05T10:00:00Z",
  done_by: "u2",
  done_by_name: "Meera",
};
const row = (overrides: Record<string, unknown>) => ({
  requirement_id: "r1",
  label: "REQ-001",
  state: "Under_Review",
  current_version: 2,
  signed_off_version: null,
  signed_off_by: null,
  signed_off_by_name: null,
  signed_off_at: null,
  protected_by: null,
  protected_by_name: null,
  protected_at: null,
  protection_reason: null,
  ...overrides,
});

describe("ComplianceQueue", () => {
  it("waits for the permissions, then for the queue", async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/me/permissions")
          ? new Response(JSON.stringify(myPermissions(["protected.signoff"])))
          : new Promise<Response>((resolve) => (release = resolve)),
      ),
    );
    renderWithProviders(<ComplianceQueue />, at);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Compliance" })).toBeInTheDocument();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Export the audit trail" })).not.toBeInTheDocument();
    release(new Response(JSON.stringify({ pending: [], protected: [] })));
    expect(await screen.findByText("Nothing is waiting.")).toBeInTheDocument();
    expect(screen.getByText(/No requirement is protected yet/)).toBeInTheDocument();
  });

  it("says when the queue could not be loaded", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions(["req.protect"]),
      "GET /api/v1/projects/p1/compliance/queue": [500, { error: { code: "boom", message: "x" } }],
    });
    renderWithProviders(<ComplianceQueue />, at);
    expect(await screen.findByRole("alert")).toHaveTextContent("The compliance queue could not be loaded.");
  });

  it("links a sign-off to the map and words each sign-off state", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions(["audit.export"]),
      "GET /api/v1/projects/p1/compliance/queue": {
        pending: [signoff, { ...signoff, id: "s2", requirement_ids: ["r20"], since: null, done_by_name: null }],
        protected: [
          row({}),
          row({
            requirement_id: "r2",
            label: "REQ-002",
            signed_off_version: 2,
            signed_off_by_name: "Meera",
            protected_at: "2027-01-01T10:00:00Z",
          }),
        ],
      },
    });
    renderWithProviders(<ComplianceQueue />, at);
    const pending = await screen.findByRole("region", { name: "Waiting for compliance (2)" });
    const links = within(pending).getAllByRole("link", { name: "Sign off REQ-020" });
    expect(links[0]).toHaveAttribute("href", "/w/w1/p/p1/map?focus=");
    expect(links[1]).toHaveAttribute("href", "/w/w1/p/p1/map?focus=r20");
    expect(within(pending).getByText(/· Meera/)).toBeInTheDocument();
    expect(within(pending).getByText("—")).toBeInTheDocument();

    const list = screen.getByRole("region", { name: "Protected requirements (2)" });
    expect(within(list).getByText("Not signed off")).toBeInTheDocument();
    expect(within(list).getByText("Signed off v2")).toBeInTheDocument();
    expect(within(list).getAllByText("Under Review · v2")).toHaveLength(2);
    expect(within(list).getAllByTitle("Protected: changes need a compliance reviewer")).toHaveLength(2);
  });

  it("exports the trail as CSV or JSON and reports a failed export", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/me/permissions": myPermissions(["audit.export"]),
      "GET /api/v1/projects/p1/compliance/queue": { pending: [], protected: [] },
      "GET /api/v1/projects/p1/compliance/audit": "a,b",
    });
    const { user } = renderWithProviders(<ComplianceQueue />, at);
    const exports = await screen.findByRole("group", { name: "Export the audit trail" });
    await user.click(within(exports).getByRole("button", { name: "Audit trail CSV" }));
    expect(await screen.findByText("Audit trail exported — the export itself is recorded")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/api/v1/projects/p1/compliance/audit?format=csv")).toBe(true);

    fetchMock.mockImplementation(async () =>
      new Response(JSON.stringify({ error: { code: "forbidden", message: "Export not allowed" } }), { status: 403 }),
    );
    await user.click(within(exports).getByRole("button", { name: "JSON" }));
    expect(await screen.findByText("Export not allowed")).toBeInTheDocument();

    fetchMock.mockImplementation(async () => {
      throw new DOMException("gone", "AbortError");
    });
    await user.click(within(exports).getByRole("button", { name: "JSON" }));
    expect(await screen.findByText("The export failed")).toBeInTheDocument();
  });
});

describe("ProtectionControl", () => {
  function renderControl(isProtected: boolean, label: string | null = "REQ-001", extra: Record<string, unknown> = {}) {
    const api = mockApi({ "GET /api/v1/me/permissions": myPermissions(["req.protect"]), ...extra });
    const view = renderWithProviders(
      <ProtectionControl projectId="p1" requirementId="r1" label={label} isProtected={isProtected} />,
    );
    return { ...api, ...view };
  }

  it("marks a requirement protected without a reason and names an unnumbered one", async () => {
    const { user, calls } = renderControl(false, null, {
      "PUT /api/v1/requirements/r1/protection": { requirement_id: "r1", is_protected: true },
    });
    await user.click(await screen.findByRole("button", { name: "Mark protected…" }));
    const form = screen.getByRole("form", { name: "Mark protected" });
    expect(within(form).getByText(/only a compliance reviewer can decide/)).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Protect" }));
    expect(await screen.findByText("The requirement is now protected")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PUT")?.body))).toEqual({ protected: true });
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("removes protection with a reason, cancels, and reports failures", async () => {
    const { user, calls, fetchMock } = renderControl(true, "REQ-001", {
      "PUT /api/v1/requirements/r1/protection": [409, { error: { code: "busy", message: "A sign-off is open" } }],
    });
    await user.click(await screen.findByRole("button", { name: "Remove protection…" }));
    const form = screen.getByRole("form", { name: "Remove protection" });
    expect(within(form).getByText(/will no longer need a compliance reviewer/)).toBeInTheDocument();
    const submit = within(form).getByRole("button", { name: "Remove protection" });
    expect(submit).toBeDisabled();

    const textarea = within(form).getByRole("textbox", { name: /Why remove it/ });
    await user.type(textarea, "  ");
    const { fireEvent } = await import("@testing-library/react");
    fireEvent.submit(form);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);

    await user.type(textarea, "Scope changed");
    await user.click(submit);
    expect(await screen.findByText("A sign-off is open")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PUT")?.body))).toEqual({
      protected: false,
      reason: "Scope changed",
    });

    fetchMock.mockImplementation(async () => new Response("garbled", { status: 200 }));
    await user.click(submit);
    expect(await screen.findByText("Could not change it")).toBeInTheDocument();

    fetchMock.mockImplementation(async () => new Response(JSON.stringify({ requirement_id: "r1" })));
    await user.click(submit);
    expect(await screen.findByText("REQ-001 is no longer protected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Remove protection…" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove protection…" })).toHaveAttribute("aria-expanded", "false"));
  });
});

describe("ProtectedBadge", () => {
  it("explains the flag with or without a reason", () => {
    renderWithProviders(
      <>
        <ProtectedBadge reason="HIPAA" />
        <ProtectedBadge />
      </>,
    );
    expect(screen.getByTitle("Protected: HIPAA")).toHaveTextContent("a compliance reviewer must approve changes");
    expect(screen.getByTitle("Protected: changes need a compliance reviewer")).toBeInTheDocument();
  });
});
