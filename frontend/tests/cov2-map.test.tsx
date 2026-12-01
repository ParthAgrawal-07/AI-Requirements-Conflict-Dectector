// Coverage for the map page (US-14, US-50, US-55): filters, layers, grouping, the time slider,
// previews, the table view and the written feed. The canvas, the Changes panel and the drawer are
// replaced by stand-ins that expose what the page hands them.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RealtimeEvent } from "../src/api/types";
import type { EventHandler } from "../src/app/socket";
import type { ChangesPanelProps } from "../src/features/analytics/ChangesPanel";
import type { GraphDelta, GraphSnapshot } from "../src/features/map/api";
import type { GraphCanvasProps } from "../src/features/map/GraphCanvas";
import { DRAFT_PREVIEW_KEY } from "../src/features/map/history";
import { MapPage } from "../src/features/map/MapPage";
import type { NodeDrawerProps } from "../src/features/map/NodeDrawer";
import { TableView } from "../src/features/map/TableView";
import { applyAll, PULSE_MS } from "../src/features/map/useGraphDeltas";
import { graphEdge, graphNode, myPermissions, page } from "./cov2-fixtures";
import { act, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({ user: { id: "u-me", full_name: "Me" }, token: "t", loading: false }),
}));

const realtime = vi.hoisted(() => ({ handler: null as EventHandler | null }));
vi.mock("../src/app/socket", async (original) => ({
  ...(await original<typeof import("../src/app/socket")>()),
  useProjectRealtime: () => undefined,
  useRealtimeEvents: (handler: EventHandler) => {
    realtime.handler = handler;
  },
}));

vi.mock("../src/features/map/GraphCanvas", async (original) => ({
  ...(await original<typeof import("../src/features/map/GraphCanvas")>()),
  GraphCanvas: (props: GraphCanvasProps) => (
    <section aria-label="canvas">
      {props.nodes.map((node) => (
        <p key={node.id}>
          <button type="button" onClick={() => props.onSelect(node.id)}>
            {node.label}
          </button>
          <span>{`${node.id} in ${props.groupOf ? String(props.groupOf(node)) : "no cluster"}`}</span>
        </p>
      ))}
      <p>{`edges ${props.edges.map((e) => e.id).join(",")}`}</p>
      <button type="button" onClick={() => props.onSelect(null)}>
        background
      </button>
      <button type="button" onClick={() => props.onHover?.(props.nodes[0]?.id ?? null)}>
        hover
      </button>
      {props.onMoved && (
        <button type="button" onClick={() => props.onMoved?.([{ requirement_id: "a", x: 1, y: 2 }])}>
          drag
        </button>
      )}
      <p>
        {props.preview
          ? `preview ${props.preview.ghostEdges.length} ghost edges, ghost ${props.preview.ghostNode?.label ?? "none"}`
          : "no preview"}
      </p>
      <p>{`focus ${props.focusId ?? "none"} depth ${props.focusDepth}`}</p>
      <p>{`pulsing ${[...props.pulsing].sort().join(",")}`}</p>
    </section>
  ),
}));

vi.mock("../src/features/analytics/ChangesPanel", () => ({
  ChangesPanel: (props: ChangesPanelProps) => (
    <aside aria-label="Changes panel">
      <p>{`until ${props.untilRevision ?? "now"} hovered ${props.hoveredNode ?? "none"}`}</p>
      <button type="button" onClick={() => props.onSelect(["b"])}>
        highlight b
      </button>
    </aside>
  ),
}));

vi.mock("../src/features/map/NodeDrawer", () => ({
  NodeDrawer: (props: NodeDrawerProps) =>
    props.requirementId ? (
      <div role="dialog" aria-label="drawer">
        <p>{`drawer ${props.requirementId}`}</p>
        <button type="button" onClick={props.onClose}>
          close drawer
        </button>
      </div>
    ) : null,
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  realtime.handler = null;
  sessionStorage.clear();
});

const ROUTE = "/w/w1/p/p1/map";
const PATH = "/w/:workspaceId/p/:projectId/map";

const NODES = [
  graphNode("a", { group: "Ops", owner_id: "u-riya" }),
  graphNode("b", { state: "Proposed", group: "Sales", owner_id: "u-gone", req_type: "non_functional" }),
  graphNode("c", { state: "Rejected", label: null, req_type: null }),
];
const EDGES = [graphEdge("ab", "a", "b"), graphEdge("ab2", "a", "b", { kind: "duplicate" })];
const snapshot = (nodes = NODES, edges = EDGES, revision = 7): GraphSnapshot => ({
  project_id: "p1",
  revision,
  nodes,
  edges,
});

const REVISIONS = [
  {
    id: "s1",
    label: "Baseline 1",
    kind: "baseline",
    baseline_revision: 1,
    graph_revision: 3,
    at: "2026-11-01T00:00:00Z",
    baseline_id: "b1",
    nodes: 1,
    edges: 0,
  },
  {
    id: null,
    label: "Now",
    kind: "now",
    baseline_revision: 2,
    graph_revision: 7,
    at: null,
    baseline_id: null,
    nodes: 3,
    edges: 2,
  },
];

function api(overrides: Record<string, unknown> = {}, granted = ["req.comment"]) {
  return mockApi({
    "GET /api/v1/projects/p1/graph": snapshot(),
    "GET /api/v1/me/permissions": myPermissions(granted),
    "GET /api/v1/workspaces/w1/members": [
      { user: { id: "u-riya", full_name: "Riya", email: "r@x" }, role: { id: "r", name: "PM" } },
    ],
    "GET /api/v1/projects/p1/graph/revisions": REVISIONS,
    "GET /api/v1/projects/p1/graph/revisions/s1": {
      project_id: "p1",
      snapshot_id: "s1",
      label: "Baseline 1",
      read_only: true,
      baseline_revision: 1,
      graph_revision: 3,
      captured_at: "2026-11-01T00:00:00Z",
      nodes: [graphNode("old")],
      edges: [],
    },
    "GET /api/v1/projects/p1/change-requests": page([]),
    "PUT /api/v1/projects/p1/graph/positions": [204, null],
    ...overrides,
  });
}

function renderMap(route = ROUTE) {
  return renderWithProviders(<MapPage />, { route, path: PATH });
}

const canvas = () => screen.getByRole("region", { name: "canvas" });

describe("MapPage filters", () => {
  it("filters by relationship kind, group, owner and search", async () => {
    api();
    const { user } = renderMap();
    await screen.findByText("3 requirements · revision 7");
    expect(within(canvas()).getByText("edges ab,ab2")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Conflicts" }));
    expect(screen.getByRole("button", { name: "Conflicts" })).toHaveAttribute("aria-pressed", "false");
    expect(within(canvas()).getByText("edges ab2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Conflicts" }));
    expect(within(canvas()).getByText("edges ab,ab2")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Group" }), "Ops");
    expect(within(canvas()).queryByRole("button", { name: "B" })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: "Group" }), "");

    await user.selectOptions(screen.getByRole("combobox", { name: "Owner" }), "u-riya");
    expect(within(canvas()).getByRole("button", { name: "A" })).toBeInTheDocument();
    expect(within(canvas()).queryByRole("button", { name: "B" })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: "Owner" }), "");

    await user.click(screen.getByRole("button", { name: "Rejected / deprecated" }));
    await user.type(screen.getByRole("searchbox", { name: "Search by ID" }), "b");
    expect(within(canvas()).getByRole("button", { name: "B" })).toBeInTheDocument();
    expect(within(canvas()).queryByRole("button", { name: "A" })).not.toBeInTheDocument();
    expect(within(canvas()).queryByText(/^c in/)).not.toBeInTheDocument();
  });

  it("turns the baseline and proposed layers off", async () => {
    api();
    const { user } = renderMap();
    await within(await screen.findByRole("region", { name: "canvas" })).findByRole("button", { name: "A" });
    await user.click(screen.getByRole("button", { name: "Baseline" }));
    expect(within(canvas()).queryByRole("button", { name: "A" })).not.toBeInTheDocument();
    expect(within(canvas()).getByRole("button", { name: "B" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Proposed" }));
    expect(within(canvas()).queryByRole("button", { name: "B" })).not.toBeInTheDocument();
  });

  it("clusters by group, type or owner", async () => {
    api();
    const { user } = renderMap();
    await screen.findByRole("region", { name: "canvas" });
    await user.click(screen.getByRole("button", { name: "Rejected / deprecated" }));
    expect(within(canvas()).getByText("a in no cluster")).toBeInTheDocument();

    const groupBy = screen.getByRole("combobox", { name: /Group by/ });
    await user.selectOptions(groupBy, "group");
    expect(within(canvas()).getByText("a in Ops")).toBeInTheDocument();
    await user.selectOptions(groupBy, "type");
    expect(within(canvas()).getByText("b in non-functional")).toBeInTheDocument();
    expect(within(canvas()).getByText("c in null")).toBeInTheDocument();
    await user.selectOptions(groupBy, "owner");
    expect(within(canvas()).getByText("a in Riya")).toBeInTheDocument();
    expect(within(canvas()).getByText("b in Another member")).toBeInTheDocument();
    expect(within(canvas()).getByText("c in Unassigned")).toBeInTheDocument();
  });

  it("clusters a large map by group from the start", async () => {
    const many = Array.from({ length: 301 }, (_, i) => graphNode(`n${i}`, { group: "Bulk" }));
    api({ "GET /api/v1/projects/p1/graph": snapshot(many, []) });
    renderMap();
    expect(await screen.findByText("n0 in Bulk")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /Group by/ })).toHaveValue("group");
  });
});

describe("MapPage focus, moves and panels", () => {
  it("opens and closes a requirement through the URL, and changes the focus depth", async () => {
    api();
    const { user } = renderMap();
    await user.click(await within(await screen.findByRole("region", { name: "canvas" })).findByRole("button", { name: "A" }));
    expect(screen.getByText("drawer a")).toBeInTheDocument();
    expect(within(canvas()).getByText("focus a depth 1")).toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: /Focus/ }), "2");
    expect(within(canvas()).getByText("focus a depth 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "close drawer" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(within(canvas()).getByRole("button", { name: "A" }));
    await user.click(within(canvas()).getByRole("button", { name: "background" }));
    expect(within(canvas()).getByText("focus none depth 2")).toBeInTheDocument();
  });

  it("saves dragged positions, tells the panel what is hovered and highlights its rows", async () => {
    const { calls } = api();
    const { user } = renderMap();
    await screen.findByRole("region", { name: "canvas" });
    await user.click(await screen.findByRole("button", { name: "drag" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT")?.body).toBe(
        JSON.stringify({ positions: [{ requirement_id: "a", x: 1, y: 2 }] }),
      ),
    );
    await user.click(screen.getByRole("button", { name: "hover" }));
    expect(screen.getByText("until 7 hovered a")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "highlight b" }));
    expect(within(canvas()).getByText("pulsing b")).toBeInTheDocument();
  });

  it("keeps a reader's layout read-only", async () => {
    api({}, []);
    renderMap();
    await screen.findByRole("region", { name: "canvas" });
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(5));
    expect(screen.queryByRole("button", { name: "drag" })).not.toBeInTheDocument();
  });

  it("shows the table view and selects from it", async () => {
    api();
    const { user } = renderMap();
    await screen.findByRole("region", { name: "canvas" });
    await user.click(screen.getByRole("button", { name: "Table view" }));
    const table = screen.getByRole("table", { name: "Requirements (2)" });
    await user.click(within(table).getByRole("button", { name: "A" }));
    expect(screen.getByText("drawer a")).toBeInTheDocument();
  });

  it("highlights what a feed sentence touched", async () => {
    api();
    const { user } = renderMap();
    await screen.findByRole("region", { name: "canvas" });
    const delta: GraphDelta = {
      project_id: "p1",
      from_revision: 7,
      to_revision: 8,
      actor_id: "u-me",
      actor_name: "Me",
      added: { nodes: [], edges: [] },
      changed: { nodes: [graphNode("a", { group: "Ops" })], edges: [] },
      removed: { node_ids: [], edge_ids: [] },
      sentences: ["Me moved REQ-A."],
    };
    act(() => realtime.handler?.(deltaEvent(delta)));
    await user.click(await screen.findByRole("button", { name: /Me moved REQ-A\./ }));
    expect(within(canvas()).getByText("pulsing a")).toBeInTheDocument();
  });
});

describe("MapPage states", () => {
  it("says when the map is loading, failed or empty", async () => {
    api({ "GET /api/v1/projects/p1/graph": [500, { error: { code: "boom", message: "x" } }] });
    const first = renderMap();
    expect(screen.getByText("Loading the map…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The map could not be loaded.");
    first.unmount();

    api({ "GET /api/v1/projects/p1/graph": snapshot([], []) });
    renderMap();
    expect(await screen.findByText(/No requirements yet/)).toBeInTheDocument();
  });

  it("shows a past map read-only from the time slider", async () => {
    api();
    renderMap();
    const slider = await screen.findByRole("slider", { name: "Map at" });
    await screen.findByRole("region", { name: "canvas" });
    act(() => {
      slider.focus();
    });
    const { fireEvent } = await import("@testing-library/react");
    fireEvent.change(slider, { target: { value: "0" } });
    expect(await screen.findByText("1 requirements · Baseline 1 (read-only)")).toBeInTheDocument();
    expect(within(canvas()).getByRole("button", { name: "OLD" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "drag" })).not.toBeInTheDocument();
    expect(screen.getByText("until 3 hovered none")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Changes" })).not.toBeInTheDocument();
  });

  it("previews an open change request from the link", async () => {
    api({
      "GET /api/v1/change-requests/cr1/graph-preview": {
        change_request_id: "cr1",
        number: 1,
        kind: "edit",
        requirement_id: "a",
        report_id: null,
        checks_pending: false,
        stale: [],
        fading_edge_ids: ["ab"],
        glowing_edges: [{ source: "a", target: "b", kind: "conflict", labels: ["x"], reason: "y" }],
        affected_node_ids: ["a"],
        removed_node_ids: [],
        sentences: ["REQ-A would conflict with REQ-B."],
      },
    });
    const { user } = renderMap(`${ROUTE}?preview_cr=cr1`);
    await screen.findByRole("region", { name: "canvas" });
    expect(within(canvas()).getByText("no preview")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Preview" }));
    expect(await within(canvas()).findByText("preview 1 ghost edges, ghost none")).toBeInTheDocument();
  });

  it("previews a pre-flight draft and clears it", async () => {
    sessionStorage.setItem(
      DRAFT_PREVIEW_KEY,
      JSON.stringify({
        projectId: "p1",
        findings: [{ category: "Conflicting", requirement_id: "a", label: "REQ-A" }],
      }),
    );
    api();
    const { user } = renderMap(`${ROUTE}?preview=draft`);
    await screen.findByRole("region", { name: "canvas" });
    expect(within(canvas()).getByText("preview 1 ghost edges, ghost Draft")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear the draft" }));
    expect(within(canvas()).getByText("no preview")).toBeInTheDocument();
  });
});

function deltaEvent(data: GraphDelta): RealtimeEvent {
  return {
    type: "graph.delta",
    workspace_id: "w1",
    project_id: "p1",
    channel_id: null,
    entity_id: null,
    at: "2026-11-21T10:42:00Z",
    data: data as unknown as Record<string, unknown>,
  };
}

describe("useGraphDeltas", () => {
  const base = (from: number, overrides: Partial<GraphDelta> = {}): GraphDelta => ({
    project_id: "p1",
    from_revision: from,
    to_revision: from + 1,
    actor_id: "u-arjun",
    actor_name: "Arjun",
    added: { nodes: [], edges: [] },
    changed: { nodes: [], edges: [] },
    removed: { node_ids: [], edge_ids: [] },
    sentences: [],
    ...overrides,
  });

  it("stops at the first gap in a batch", () => {
    expect(applyAll(snapshot(), [base(7), base(9), base(10)])).toBeNull();
  });

  it("applies a layout-only delta silently, and stops pulsing after a while", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = api();
    renderMap();
    await screen.findByRole("region", { name: "canvas" });

    act(() => realtime.handler?.(deltaEvent(base(7, { changed: { nodes: [graphNode("a", { x: 99 })], edges: [] } }))));
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.getByText("Changes appear here as they happen.")).toBeInTheDocument();

    act(() =>
      realtime.handler?.(
        deltaEvent(base(8, { removed: { node_ids: [], edge_ids: ["ab2"] }, sentences: ["Arjun removed a link."] })),
      ),
    );
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Arjun removed a link.");
    expect(within(canvas()).getByText("edges ab")).toBeInTheDocument();

    act(() =>
      realtime.handler?.(
        deltaEvent(base(9, { added: { nodes: [], edges: [graphEdge("bc", "b", "a")] }, sentences: ["Arjun linked B."] })),
      ),
    );
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(within(canvas()).getByText("pulsing bc")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(PULSE_MS);
    });
    expect(within(canvas()).getByText("pulsing")).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/api/v1/projects/p1/graph")).toHaveLength(1);
  });

  it("drops a pending batch when the page closes", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api();
    const { unmount } = renderMap();
    await screen.findByRole("region", { name: "canvas" });
    act(() => realtime.handler?.(deltaEvent(base(7, { sentences: ["x"] }))));
    unmount();
    expect(() => vi.advanceTimersByTime(1000)).not.toThrow();
  });
});

describe("TableView", () => {
  it("writes owners, missing types and confidence in words", () => {
    const onSelect = vi.fn();
    renderWithProviders(
      <TableView
        nodes={[
          graphNode("a", { is_protected: true, owner_id: "u1", group: "Ops" }),
          graphNode("b", { label: null, req_type: null, owner_id: "u-gone" }),
          graphNode("c"),
        ]}
        edges={[
          graphEdge("e1", "a", "b", { severity: null, confidence: null }),
          graphEdge("e2", "zz", "yy", { kind: "link" }),
        ]}
        names={new Map([["u1", "Riya"]])}
        onSelect={onSelect}
      />,
    );
    const requirements = screen.getByRole("table", { name: "Requirements (3)" });
    expect(within(requirements).getByText("Unassigned")).toBeInTheDocument();
    expect(within(requirements).getByLabelText("Protected")).toBeInTheDocument();
    expect(within(requirements).getByText("Riya")).toBeInTheDocument();
    expect(within(requirements).getByText("A member")).toBeInTheDocument();
    expect(within(requirements).getByRole("button", { name: "Unnumbered" })).toBeInTheDocument();
    const relationships = screen.getByRole("table", { name: "Relationships (2)" });
    expect(within(relationships).getByText("A conflicts with Unnumbered")).toBeInTheDocument();
    expect(within(relationships).getByText("— is linked to —")).toBeInTheDocument();
    expect(within(relationships).getAllByText("—").length).toBeGreaterThanOrEqual(2);
  });
});
