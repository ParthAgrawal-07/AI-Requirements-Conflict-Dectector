// Coverage for the map canvas (US-14, US-50, US-55): elements are added, changed and removed by id,
// only unplaced nodes are laid out, and taps, hovers and drags reach the page. jsdom has no canvas,
// so Cytoscape runs headless here with the component's real handlers and stylesheet.
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render } from "@testing-library/react";
import type { Core, CytoscapeOptions, NodeSingular } from "cytoscape";
import type { GraphEdge, GraphNode } from "../src/features/map/api";
import { GraphCanvas, toElements, type GraphCanvasProps } from "../src/features/map/GraphCanvas";
import type { PreviewOverlay } from "../src/features/map/history";

const created = vi.hoisted(() => ({ cy: null as Core | null }));
vi.mock("cytoscape", async (original) => {
  const real = (await original<{ default: (options: CytoscapeOptions) => Core }>()).default;
  return {
    default: (options: CytoscapeOptions) => {
      created.cy = real({ ...options, container: undefined, headless: true, styleEnabled: true });
      return created.cy;
    },
  };
});

afterEach(() => {
  created.cy = null;
});

const node = (id: string, overrides: Partial<GraphNode> = {}): GraphNode => ({
  id,
  label: id.toUpperCase(),
  state: "Approved",
  group: null,
  owner_id: null,
  req_type: "functional",
  origin: "document",
  is_protected: false,
  open_issues: 0,
  x: 10,
  y: 20,
  ...overrides,
});
const edge = (id: string, source: string, target: string, overrides: Partial<GraphEdge> = {}): GraphEdge => ({
  id,
  source,
  target,
  kind: "conflict",
  status: "flagged",
  severity: "high",
  confidence: 0.9,
  ...overrides,
});
const overlay = (overrides: Partial<PreviewOverlay> = {}): PreviewOverlay => ({
  fadingEdgeIds: new Set(),
  ghostEdges: [],
  affectedNodeIds: new Set(),
  removedNodeIds: new Set(),
  ...overrides,
});

function props(overrides: Partial<GraphCanvasProps> = {}): GraphCanvasProps {
  return {
    nodes: [],
    edges: [],
    pulsing: new Set(),
    focusId: null,
    focusDepth: 1,
    onSelect: vi.fn(),
    onMoved: vi.fn(),
    ...overrides,
  };
}

const cy = (): Core => {
  if (!created.cy) throw new Error("no canvas");
  return created.cy;
};

describe("toElements", () => {
  it("writes every class the stylesheet needs", () => {
    const nodes = [
      node("a", { label: null, req_type: null, is_protected: true, origin: "post", group: "Ops" }),
      node("b", { state: "Under_Review" }),
      node("c"),
    ];
    const edges = [
      edge("e1", "a", "b", { severity: "low", link_kind: "refines", kind: "link" }),
      edge("e2", "b", "c"),
      edge("e3", "a", "zz"),
      edge("e4", "c", "c", { kind: "duplicate" }),
      edge("e5", "c", "c", { kind: "ambiguous" }),
      edge("e6", "c", "c", { kind: "incomplete" }),
    ];
    const elements = toElements(
      nodes,
      edges,
      overlay({ affectedNodeIds: new Set(["a"]), removedNodeIds: new Set(["b"]), fadingEdgeIds: new Set(["e2"]) }),
      (n) => n.group,
    );
    const byId = new Map(elements.map((e) => [String(e.data.id), e]));
    expect(byId.get("cluster:Ops")?.classes).toBe("cluster");
    expect(byId.get("a")?.data).toMatchObject({ label: "—", req_type: "", parent: "cluster:Ops" });
    expect(byId.get("a")?.classes).toBe("state-approved protected posted preview-affected");
    expect(byId.get("b")?.classes).toBe("state-under_review preview-removed");
    expect(byId.get("b")?.data.parent).toBeUndefined();
    expect(byId.get("c")?.data.label).toBe("C ? …");
    expect(byId.get("e1")?.classes).toBe("kind-link status-flagged human-link");
    expect(byId.get("e2")?.classes).toBe("kind-conflict status-flagged high preview-fade");
    expect(byId.has("e3")).toBe(false);
    expect(byId.has("e4")).toBe(false);
  });

  it("places a draft beside the requirements it affects", () => {
    const elements = toElements(
      [node("a", { x: 0, y: 0 }), node("b", { x: 100, y: 50 }), node("c", { x: null, y: null })],
      [],
      overlay({
        affectedNodeIds: new Set(["a", "b", "c"]),
        ghostNode: { id: "draft", label: "Draft" },
        ghostEdges: [
          { source: "a", target: "b", kind: "conflict", labels: ["Draft", "REQ-1"], reason: "x" },
          { source: "a", target: "a", kind: "conflict", labels: [], reason: "self" },
          { source: "zz", target: "a", kind: "conflict", labels: [], reason: "unknown source" },
          { source: "a", target: "zz", kind: "conflict", labels: [], reason: "unknown target" },
        ],
      }),
    );
    const ghost = elements.find((e) => e.data.id === "ghost-draft");
    expect(ghost?.position).toEqual({ x: 50, y: 25 });
    const ghostEdges = elements.filter((e) => String(e.data.id).startsWith("ghost-edge"));
    expect(ghostEdges).toHaveLength(1);
    expect(ghostEdges[0].data).toMatchObject({ id: "ghost-edge-0-a-b", label: "Draft, REQ-1" });
  });

  it("falls back to the map centre, then to a fixed spot, for a draft", () => {
    const centre = toElements(
      [node("a", { x: 0, y: 0 }), node("b", { x: 20, y: 40 })],
      [],
      overlay({ ghostNode: { id: "d", label: "Draft" } }),
    );
    expect(centre.find((e) => e.data.id === "ghost-d")?.position).toEqual({ x: 10, y: 20 });
    const nowhere = toElements(
      [node("a", { x: null, y: null })],
      [],
      overlay({ ghostNode: { id: "d", label: "Draft" } }),
    );
    expect(nowhere.find((e) => e.data.id === "ghost-d")?.position).toEqual({ x: 80, y: 80 });
  });
});

describe("GraphCanvas", () => {
  it("lays out a new map, saves the positions and describes itself", () => {
    const onMoved = vi.fn();
    const { getByRole } = render(
      <GraphCanvas
        {...props({
          nodes: [node("a", { x: null, y: null }), node("b", { x: null, y: null })],
          edges: [edge("e1", "a", "b")],
          onMoved,
        })}
      />,
    );
    expect(getByRole("img")).toHaveAccessibleName(
      "Requirements map: 2 requirements, 1 relationships. The table view lists the same data.",
    );
    expect(cy().nodes()).toHaveLength(2);
    expect(onMoved).toHaveBeenCalledOnce();
    expect(onMoved.mock.calls[0][0].map((p: { requirement_id: string }) => p.requirement_id).sort()).toEqual([
      "a",
      "b",
    ]);
  });

  it("places only newcomers beside the existing layout, and updates and removes by id", () => {
    const onMoved = vi.fn();
    const a = node("a", { x: 0, y: 0 });
    const b = node("b", { x: 100, y: 0 });
    const { rerender } = render(<GraphCanvas {...props({ nodes: [a, b], onMoved })} />);
    expect(onMoved).not.toHaveBeenCalled();

    const fresh = node("c", { x: null, y: null });
    rerender(<GraphCanvas {...props({ nodes: [a, b, fresh], onMoved: null })} />);
    rerender(<GraphCanvas {...props({ nodes: [a, b, fresh], onMoved })} />);
    const d = node("d", { x: null, y: null });
    rerender(<GraphCanvas {...props({ nodes: [a, b, fresh, d], onMoved })} />);
    expect(onMoved).toHaveBeenCalledWith([expect.objectContaining({ requirement_id: "d" })]);
    expect(cy().getElementById("d").position("x")).toBeGreaterThan(100);

    rerender(
      <GraphCanvas
        {...props({ nodes: [{ ...a, state: "Deprecated", x: 5, y: 6 }, b, fresh, d], edges: [edge("e1", "a", "b")], onMoved })}
      />,
    );
    expect(cy().getElementById("a").hasClass("state-deprecated")).toBe(true);
    expect(cy().getElementById("a").position()).toEqual({ x: 5, y: 6 });

    // A node the member is dragging keeps where the pointer has it.
    const collection: { grabbed: () => boolean } = Object.getPrototypeOf(cy().getElementById("b"));
    const grabbed = vi
      .spyOn(collection, "grabbed")
      .mockImplementation(function (this: NodeSingular) {
        return this.id() === "b";
      });
    rerender(<GraphCanvas {...props({ nodes: [a, { ...b, x: 999, y: 999 }], onMoved })} />);
    grabbed.mockRestore();
    expect(cy().getElementById("b").position()).toEqual({ x: 100, y: 0 });
    expect(cy().getElementById("c").nonempty()).toBe(false);
    expect(cy().getElementById("e1").nonempty()).toBe(false);
  });

  it("moves nodes between clusters and draws ghosts that are never laid out", () => {
    const onMoved = vi.fn();
    const a = node("a", { group: "Ops" });
    const b = node("b", { group: "Sales" });
    const c = node("c", { group: "Ops" });
    const groupOf = (n: GraphNode) => n.group;
    const { rerender } = render(<GraphCanvas {...props({ nodes: [a, b, c], groupOf, onMoved })} />);
    expect(cy().getElementById("a").data("parent")).toBe("cluster:Ops");

    rerender(<GraphCanvas {...props({ nodes: [{ ...a, group: "Sales" }, b, c], groupOf, onMoved })} />);
    expect(cy().getElementById("a").parent().id()).toBe("cluster:Sales");
    expect(cy().getElementById("c").parent().id()).toBe("cluster:Ops");

    rerender(
      <GraphCanvas
        {...props({
          nodes: [{ ...a, group: "Sales" }, b, c],
          groupOf,
          onMoved,
          preview: overlay({ ghostNode: { id: "d", label: "Draft" }, affectedNodeIds: new Set(["a"]) }),
        })}
      />,
    );
    expect(cy().getElementById("ghost-d").nonempty()).toBe(true);
    expect(onMoved).not.toHaveBeenCalled();
  });

  it("reports taps, hovers and drags on requirements only", () => {
    const onSelect = vi.fn();
    const onMoved = vi.fn();
    const onHover = vi.fn();
    render(
      <GraphCanvas
        {...props({
          nodes: [node("a", { group: "Ops" })],
          groupOf: (n) => n.group,
          preview: overlay({ ghostNode: { id: "d", label: "Draft" } }),
          onSelect,
          onMoved,
          onHover,
        })}
      />,
    );
    const a = cy().getElementById("a");
    act(() => {
      a.emit("tap");
      cy().getElementById("ghost-d").emit("tap");
      cy().getElementById("cluster:Ops").emit("tap");
      cy().emit("tap");
    });
    expect(onSelect.mock.calls).toEqual([["a"], [null]]);

    act(() => {
      a.emit("mouseover");
      cy().getElementById("ghost-d").emit("mouseover");
      cy().getElementById("cluster:Ops").emit("mouseover");
      a.emit("mouseout");
    });
    expect(onHover.mock.calls).toEqual([["a"], [null], [null], [null]]);

    act(() => {
      a.position({ x: 42, y: 24 });
      a.emit("dragfree");
      cy().getElementById("ghost-d").emit("dragfree");
      cy().getElementById("cluster:Ops").emit("dragfree");
    });
    expect(onMoved).toHaveBeenCalledOnce();
    expect(onMoved).toHaveBeenCalledWith([{ requirement_id: "a", x: 42, y: 24 }]);
  });

  it("works without hover or move handlers", () => {
    render(<GraphCanvas {...props({ nodes: [node("a")], onMoved: null })} />);
    const a = cy().getElementById("a");
    expect(() =>
      act(() => {
        a.emit("mouseover");
        a.emit("mouseout");
        a.emit("dragfree");
      }),
    ).not.toThrow();
  });

  it("pulses changed elements and fades everything outside the focus", () => {
    const nodes = [node("a"), node("b"), node("c"), node("d")];
    const edges = [edge("ab", "a", "b"), edge("bc", "b", "c"), edge("cd", "c", "d")];
    const { rerender } = render(
      <GraphCanvas {...props({ nodes, edges, pulsing: new Set(["a"]), focusId: "a", focusDepth: 1 })} />,
    );
    expect(cy().getElementById("a").hasClass("pulse")).toBe(true);
    expect(cy().getElementById("a").selected()).toBe(true);
    expect(cy().getElementById("b").hasClass("faded")).toBe(false);
    expect(cy().getElementById("c").hasClass("faded")).toBe(true);

    rerender(<GraphCanvas {...props({ nodes, edges, focusId: "a", focusDepth: 2 })} />);
    expect(cy().getElementById("a").hasClass("pulse")).toBe(false);
    expect(cy().getElementById("c").hasClass("faded")).toBe(false);
    expect(cy().getElementById("d").hasClass("faded")).toBe(true);

    rerender(<GraphCanvas {...props({ nodes, edges, focusId: "gone" })} />);
    expect(cy().elements(".faded")).toHaveLength(0);
  });

  it("destroys the canvas on unmount", () => {
    const { unmount } = render(<GraphCanvas {...props({ nodes: [node("a")] })} />);
    const instance = cy();
    unmount();
    expect(instance.destroyed()).toBe(true);
  });
});
