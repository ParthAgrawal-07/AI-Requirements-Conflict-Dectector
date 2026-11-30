// Coverage for the requirement drawer opened from the map (US-10, US-14, US-36, US-37): readiness,
// lifecycle moves with a reason and an accepted risk, findings, the timeline and ownership. The
// panels it hosts have their own tests and are stand-ins here.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { OwnershipRequestDialogProps } from "../src/features/requirements/OwnershipRequestDialog";
import type { ReviewActionsProps } from "../src/features/review/ReviewActions";
import { NodeDrawer } from "../src/features/map/NodeDrawer";
import { finding, myPermissions, page, requirementDetail } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/features/discussion/DiscussionPanel", () => ({
  DiscussionPanel: () => <p>discussion</p>,
}));
vi.mock("../src/features/compliance/ProtectionControl", () => ({
  ProtectionControl: () => <p>protection</p>,
}));
vi.mock("../src/features/review/ReviewActions", () => ({
  ReviewActions: ({ finding: f }: ReviewActionsProps) => <p>{`review ${f.id}`}</p>,
}));
vi.mock("../src/features/requirements/Timeline", () => ({
  Timeline: ({ requirementId }: { requirementId: string }) => <p>{`timeline ${requirementId}`}</p>,
}));
vi.mock("../src/features/requirements/OwnershipRequestDialog", () => ({
  OwnershipRequestDialog: (props: OwnershipRequestDialogProps) => (
    <div>
      <p>{`ownership request ${props.canRequest} manage ${props.canManage}`}</p>
      <button type="button" onClick={props.onClose}>
        close ownership
      </button>
    </div>
  ),
}));

afterEach(() => {
  vi.unstubAllGlobals();
});

function renderDrawer(requirementId: string | null = "r1", onClose = vi.fn()) {
  return renderWithProviders(
    <NodeDrawer projectId="p1" requirementId={requirementId} names={new Map()} onClose={onClose} />,
    { route: "/w/w1/p/p1/map", path: "/w/:workspaceId/p/:projectId/map" },
  );
}

const READY = requirementDetail({
  priority: "must",
  is_protected: true,
  rationale: "Auditors asked for it.",
  owner_name: "Riya",
  allowed_transitions: ["Approved", "Rejected", "Under_Review"],
  readiness: { analysis_current: false, open_high_findings: ["f1"], needs_signoff: true },
});

describe("NodeDrawer", () => {
  it("shows nothing while closed, then loading and a failed read", async () => {
    mockApi({ "GET /api/v1/requirements/r1": [500, { error: { code: "boom", message: "x" } }] });
    const closed = renderDrawer(null);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    closed.unmount();

    renderDrawer();
    expect(screen.getByRole("dialog", { name: "Requirement" })).toBeInTheDocument();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("This requirement could not be loaded.");
  });

  it("shows readiness, the protected mark, the rationale and the change link", async () => {
    mockApi({
      "GET /api/v1/requirements/r1": READY,
      "GET /api/v1/me/permissions": myPermissions(["rcr.open", "req.propose"]),
      "GET /api/v1/projects/p1/findings": page([
        finding({
          clarification: {
            id: "c1",
            finding_id: "f1",
            question: "Which timeout wins?",
            addressed_to: null,
            answered: false,
            resolution: null,
            resolved_by: null,
            resolved_at: null,
          },
        }),
        finding({
          id: "f2",
          category: "Ambiguous",
          requirements: [{ ...finding().requirements[0], label: null }],
        }),
      ]),
    });
    renderDrawer();
    const dialog = await screen.findByRole("dialog", { name: "REQ-001" });
    expect(await within(dialog).findByText("MUST")).toBeInTheDocument();
    expect(within(dialog).getByText("Auditors asked for it.")).toBeInTheDocument();
    expect(within(dialog).getByText(/Riya/)).toBeInTheDocument();
    expect(await within(dialog).findByRole("link", { name: "Propose change" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/changes/new?requirement=r1",
    );
    const lifecycle = within(dialog).getByRole("region", { name: "Lifecycle" });
    expect(within(lifecycle).getByText(/✗ Analysis has finished/)).toBeInTheDocument();
    expect(within(lifecycle).getByText(/✗ Compliance sign-off/)).toBeInTheDocument();
    expect(within(lifecycle).getByText(/1 High-severity finding open/)).toBeInTheDocument();

    const findings = within(dialog).getByRole("region", { name: "Findings" });
    expect(await within(findings).findByText("Which timeout wins?")).toBeInTheDocument();
    expect(within(findings).getByText(/REQ-001 ↔ REQ-002 · 86% confidence/)).toBeInTheDocument();
    expect(within(findings).getByText(/— · 86% confidence/)).toBeInTheDocument();
    expect(within(findings).getByText("review f2")).toBeInTheDocument();
  });

  it("approves with an accepted risk and a reason", async () => {
    const { calls } = mockApi({
      "GET /api/v1/requirements/r1": READY,
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/findings": page([]),
      "PATCH /api/v1/requirements/r1": { ...READY, state: "Approved", allowed_transitions: [] },
    });
    const { user } = renderDrawer();
    await screen.findByRole("dialog", { name: "REQ-001" });
    expect(await screen.findByText("None open. Analysis can miss conflicts.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Propose change" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /Accept the risk/ }));
    await user.type(screen.getByRole("textbox", { name: "Reason" }), "  Known trade-off  ");
    await user.click(screen.getByRole("button", { name: "Approve" }));

    expect(await screen.findByText("REQ-001 is now Approved")).toBeInTheDocument();
    const patch = calls.find((c) => c.method === "PATCH");
    expect(JSON.parse(String(patch?.body))).toEqual({
      state: "Approved",
      version: 2,
      reason: "Known trade-off",
      accepted_risk: true,
    });
  });

  it("asks for a reason before rejecting, and reports a refused move", async () => {
    const { calls } = mockApi({
      "GET /api/v1/requirements/r1": READY,
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/findings": page([]),
      "PATCH /api/v1/requirements/r1": [409, { error: { code: "stale", message: "Someone changed it" } }],
    });
    const { user } = renderDrawer();
    await user.click(await screen.findByRole("button", { name: "Reject…" }));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await user.type(screen.getByRole("textbox", { name: "Reason" }), "Out of scope");
    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(await screen.findByText("Someone changed it")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")?.body))).toMatchObject({
      state: "Rejected",
      reason: "Out of scope",
    });
  });

  it("names an unnumbered requirement and reports an unreadable answer", async () => {
    const plain = requirementDetail({
      source_req_id: null,
      state: "Approved",
      allowed_transitions: ["Implemented", "Deprecated"],
    });
    const api = mockApi({
      "GET /api/v1/requirements/r1": plain,
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/findings": page([]),
      "PATCH /api/v1/requirements/r1": { ...plain, state: "Implemented" },
    });
    const { user } = renderDrawer();
    expect(await screen.findByRole("dialog", { name: "Requirement" })).toBeInTheDocument();
    expect(await screen.findByText(/Approved · v2/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mark implemented" }));
    expect(await screen.findByText("Requirement is now Implemented")).toBeInTheDocument();
    expect(JSON.parse(String(api.calls.find((c) => c.method === "PATCH")?.body))).toEqual({
      state: "Implemented",
      version: 2,
    });

    api.fetchMock.mockImplementation(async () => new Response("garbled", { status: 200 }));
    await user.click(screen.getByRole("button", { name: "Deprecate" }));
    expect(await screen.findByText("Could not change it")).toBeInTheDocument();
  });

  it("shows the readiness of a clean, unprotected requirement", async () => {
    mockApi({
      "GET /api/v1/requirements/r1": requirementDetail({ allowed_transitions: ["Approved"] }),
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/findings": page([]),
    });
    renderDrawer();
    const lifecycle = await screen.findByRole("region", { name: "Lifecycle" });
    expect(within(lifecycle).getByText(/✓ Analysis has finished/)).toBeInTheDocument();
    expect(within(lifecycle).getByText(/✓ No High-severity finding open/)).toBeInTheDocument();
    expect(within(lifecycle).queryByText(/Compliance sign-off/)).not.toBeInTheDocument();
    expect(within(lifecycle).queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("shows the sign-off as done once signed off", async () => {
    mockApi({
      "GET /api/v1/requirements/r1": requirementDetail({
        is_protected: true,
        allowed_transitions: ["Approved"],
      }),
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/findings": page([]),
    });
    renderDrawer();
    expect(await screen.findByText(/✓ Compliance sign-off/)).toBeInTheDocument();
  });

  it("opens the timeline and the ownership request", async () => {
    mockApi({
      "GET /api/v1/requirements/r1": requirementDetail(),
      "GET /api/v1/me/permissions": myPermissions(["req.propose"]),
      "GET /api/v1/projects/p1/findings": page([]),
    });
    const { user } = renderDrawer();
    await user.click(await screen.findByRole("button", { name: "Show the timeline" }));
    expect(screen.getByText("timeline r1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hide the timeline" }));
    expect(screen.queryByText("timeline r1")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Lifecycle" })).not.toBeInTheDocument();

    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(3));
    await user.click(screen.getByRole("button", { name: "Ownership…" }));
    expect(screen.getByText("ownership request true manage false")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "close ownership" }));
    expect(screen.queryByText(/ownership request/)).not.toBeInTheDocument();
  });
});
