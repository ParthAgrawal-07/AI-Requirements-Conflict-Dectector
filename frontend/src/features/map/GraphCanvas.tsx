// The map canvas (Abhijeet — US-14; Cytoscape.js, chosen in the Sprint 0 spike for 500 nodes and
// 2,000 edges, NFR-33). The canvas is updated in place: elements are added, changed and removed by
// id, so a delta never re-lays-out the map and nothing jumps (interface design §9 "Stable layout").
// Sprint 6 (Pranshu, US-50): a Preview overlay — edges a change would remove fade, edges it would
// add glow as ghosts, a pre-flight draft is a ghost node — and hover, for the Changes panel.

import { useEffect, useRef } from "react";
import cytoscape, {
  type Core,
  type ElementDefinition,
  type StylesheetStyle,
} from "cytoscape";
import type { EdgeKind, GraphEdge, GraphNode } from "./api";
import type { PreviewOverlay } from "./history";

export interface GraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  pulsing: ReadonlySet<string>;
  focusId: string | null;
  focusDepth: 1 | 2;
  onSelect: (requirementId: string | null) => void;
  /** Called with positions the canvas chose or the member dragged; null = read-only layout. */
  onMoved: ((positions: { requirement_id: string; x: number; y: number }[]) => void) | null;
  /** US-50: what a change request or a draft would do, drawn over the map (never saved). */
  preview?: PreviewOverlay | null;
  /** US-55: the node under the pointer (null when it leaves), so the panel can list its changes. */
  onHover?: (requirementId: string | null) => void;
  /** US-50: cluster nodes into boxes by this label (stakeholder group, type, owner); null = none. */
  groupOf?: ((node: GraphNode) => string | null) | null;
}

const GHOST = "ghost-";
const CLUSTER = "cluster:";

const SHAPE: Record<string, string> = {
  functional: "round-rectangle",
  non_functional: "ellipse",
  constraint: "diamond",
};
const EDGE_LABEL: Partial<Record<EdgeKind, string>> = {
  conflict: "conflicts",
  duplicate: "duplicates",
  depends_on: "depends on",
};
const BADGE: Partial<Record<EdgeKind, string>> = { ambiguous: "?", incomplete: "…" };
// Findings still awaiting or past a decision that keeps them; dismissed or merged ones don't glow.
const OPEN: ReadonlySet<GraphEdge["status"]> = new Set(["flagged", "confirmed", "reclassified"]);

/** Nodes and the edges between two requirements. A single-requirement finding is a badge on its
 *  node's label ("REQ-040 ?"), not a loop. Classes carry everything the stylesheet needs. */
export function toElements(
  nodes: GraphNode[],
  edges: GraphEdge[],
  preview: PreviewOverlay | null = null,
  groupOf: ((node: GraphNode) => string | null) | null = null,
): ElementDefinition[] {
  const parents = new Map<string, string>();
  if (groupOf) {
    for (const node of nodes) {
      const name = groupOf(node);
      if (name) parents.set(node.id, `${CLUSTER}${name}`);
    }
  }
  const badges = new Map<string, Set<string>>();
  for (const edge of edges) {
    const badge = BADGE[edge.kind];
    if (edge.source === edge.target && badge) {
      badges.set(edge.source, (badges.get(edge.source) ?? new Set()).add(badge));
    }
  }
  const ids = new Set(nodes.map((n) => n.id));
  const inConflict = new Set<string>();
  for (const edge of edges) {
    if (
      edge.kind === "conflict" &&
      edge.source !== edge.target &&
      ids.has(edge.source) &&
      ids.has(edge.target) &&
      OPEN.has(edge.status)
    ) {
      inConflict.add(edge.source).add(edge.target);
    }
  }
  return [
    // Cluster boxes first: a parent must exist before its children are added.
    ...[...new Set(parents.values())].map(
      (id): ElementDefinition => ({
        group: "nodes",
        data: { id, label: id.slice(CLUSTER.length), req_type: "" },
        classes: "cluster",
      }),
    ),
    ...nodes.map(
      (node): ElementDefinition => ({
        group: "nodes",
        data: {
          id: node.id,
          label: [node.label ?? "—", ...(badges.get(node.id) ?? [])].join(" "),
          req_type: node.req_type ?? "",
          ...(parents.has(node.id) ? { parent: parents.get(node.id) } : {}),
        },
        classes: [
          `state-${node.state.toLowerCase()}`,
          node.is_protected ? "protected" : "",
          node.origin === "post" ? "posted" : "",
          inConflict.has(node.id) ? "in-conflict" : "",
          preview?.affectedNodeIds.has(node.id) ? "preview-affected" : "",
          preview?.removedNodeIds.has(node.id) ? "preview-removed" : "",
        ]
          .filter(Boolean)
          .join(" "),
        position: node.x !== null && node.y !== null ? { x: node.x, y: node.y } : undefined,
      }),
    ),
    ...edges
      .filter((e) => e.source !== e.target && ids.has(e.source) && ids.has(e.target))
      .map(
        (edge): ElementDefinition => ({
          group: "edges",
          data: { id: edge.id, source: edge.source, target: edge.target, label: EDGE_LABEL[edge.kind] ?? "" },
          classes:
            `kind-${edge.kind} status-${edge.status}${edge.severity === "high" ? " high" : ""}` +
            `${edge.link_kind ? ` human link-${edge.link_kind}` : ""}` +
            `${preview?.fadingEdgeIds.has(edge.id) ? " preview-fade" : ""}`,
        }),
      ),
    ...ghosts(preview, ids),
  ];
}

/** The overlay's own elements: a ghost node for a draft, ghost edges for what would appear. */
function ghosts(preview: PreviewOverlay | null, ids: Set<string>): ElementDefinition[] {
  if (!preview) return [];
  const result: ElementDefinition[] = [];
  const known = new Set(ids);
  if (preview.ghostNode) {
    known.add(preview.ghostNode.id);
    result.push({
      group: "nodes",
      data: { id: preview.ghostNode.id, label: preview.ghostNode.label, req_type: "" },
      classes: "preview-ghost",
    });
  }
  preview.ghostEdges.forEach((edge, index) => {
    if (edge.source === edge.target || !known.has(edge.source) || !known.has(edge.target)) return;
    result.push({
      group: "edges",
      data: { id: `${GHOST}${index}`, source: edge.source, target: edge.target },
      classes: `kind-${edge.kind} preview-ghost`,
    });
  });
  return result;
}

// Cytoscape cannot read CSS variables, so the stylesheet is built from the design tokens when the
// graph mounts (light values are the fallback, e.g. in jsdom). The map then follows the theme.
const TOKEN_FALLBACK = {
  sheet: "#ffffff",
  sunken: "#f4f6f8",
  ink: "#17202b",
  inkSoft: "#4f5c6b",
  inkFaint: "#5f6b78",
  line: "#c3ccd5",
  accent: "#2b59c3",
  accentSoft: "#e9effc",
  approved: "#1d7a4e",
  approvedSoft: "#e6f4ec",
  proposed: "#94610a",
  proposedSoft: "#fbf3e2",
  conflict: "#ae3219",
  conflictSoft: "#fdece7",
  duplicate: "#0d7680",
};
type GraphTokens = typeof TOKEN_FALLBACK;

const TOKEN_VARS: Record<keyof GraphTokens, string> = {
  sheet: "--paper-raised",
  sunken: "--paper-sunken",
  ink: "--ink",
  inkSoft: "--ink-soft",
  inkFaint: "--ink-faint",
  line: "--line-strong",
  accent: "--accent",
  accentSoft: "--accent-soft",
  approved: "--approved",
  approvedSoft: "--approved-soft",
  proposed: "--proposed",
  proposedSoft: "--proposed-soft",
  conflict: "--conflict",
  conflictSoft: "--conflict-soft",
  duplicate: "--duplicate",
};

function readTokens(): GraphTokens {
  const computed = getComputedStyle(document.documentElement);
  const tokens = { ...TOKEN_FALLBACK };
  for (const key of Object.keys(TOKEN_VARS) as (keyof GraphTokens)[]) {
    const value = computed.getPropertyValue(TOKEN_VARS[key]).trim();
    if (value) tokens[key] = value;
  }
  return tokens;
}

const graphStyle = (t: GraphTokens): StylesheetStyle[] => [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "font-family": "JetBrains Mono, monospace",
      color: t.ink,
      "font-size": 11,
      "text-valign": "center",
      width: "label",
      height: 32,
      padding: "8px",
      "background-color": t.sheet,
      "border-width": 2,
      "border-color": t.ink,
      shape: "round-rectangle",
    },
  },
  ...Object.entries(SHAPE).map(([type, shape]) => ({
    selector: `node[req_type = "${type}"]`,
    style: { shape: shape as cytoscape.Css.NodeShape },
  })),
  { selector: "node.state-approved, node.state-implemented", style: { "border-style": "solid", "border-color": t.approved, "background-color": t.approvedSoft } },
  { selector: "node.state-proposed", style: { "border-style": "dashed", "border-color": t.proposed, "background-color": t.proposedSoft } },
  { selector: "node.state-under_review", style: { "border-style": "dashed", "border-color": t.accent, "background-color": t.accentSoft } },
  { selector: "node.state-rejected, node.state-deprecated", style: { "border-style": "dotted", "background-color": t.sunken, opacity: 0.5 } },
  { selector: "node.in-conflict", style: { "border-color": t.conflict, "background-color": t.conflictSoft } },
  { selector: "node.protected", style: { "border-width": 4 } },
  { selector: "node:selected", style: { "border-color": t.accent, "border-width": 4 } },
  { selector: "edge", style: { width: 2, "curve-style": "bezier", "line-color": t.inkFaint, opacity: 0.8 } },
  {
    selector: "edge[label]",
    style: {
      label: "data(label)",
      color: t.inkSoft,
      "font-size": 10,
      "text-background-color": t.sheet,
      "text-background-opacity": 1,
      "text-background-padding": "2px",
      "text-rotation": "autorotate",
    },
  },
  // Kind by colour AND line style (never colour alone, NFR-29); the legend says it in words.
  { selector: "edge.kind-conflict", style: { "line-color": t.conflict, "line-style": "solid", width: 3 } },
  { selector: "edge.kind-duplicate", style: { "line-color": t.duplicate, "line-style": "dashed" } },
  {
    selector: "edge.kind-depends_on",
    style: { "line-color": t.inkSoft, "target-arrow-shape": "triangle", "target-arrow-color": t.inkSoft },
  },
  { selector: "edge.kind-link", style: { "line-color": t.line, "line-style": "dotted" } },
  { selector: "edge.high", style: { width: 5 } },
  { selector: "edge.status-confirmed", style: { opacity: 1 } },
  { selector: ".faded", style: { opacity: 0.12 } },
  { selector: "node.hovered", style: { "border-color": t.accent, "border-width": 4, "overlay-color": t.accent, "overlay-opacity": 0.12, "overlay-padding": 6 } },
  { selector: "node.hover-edge", style: { "border-color": t.accent, "border-width": 3 } },
  { selector: "edge.hover-edge", style: { "line-color": t.accent, "target-arrow-color": t.accent, width: 3, opacity: 1 } },
  { selector: ".hover-dim", style: { opacity: 0.18 } },
  { selector: ".pulse", style: { "overlay-color": t.accent, "overlay-opacity": 0.25, "overlay-padding": 8 } },
  { selector: "node.cluster", style: { label: "data(label)", shape: "round-rectangle", "background-color": t.sunken, "background-opacity": 0.35, "border-color": t.line, "border-width": 1, "border-style": "dashed", "font-size": 12, "text-valign": "top", "text-halign": "center", padding: "16px" } },
  { selector: "node.preview-affected", style: { "border-color": t.accent, "border-width": 4 } },
  { selector: "node.preview-removed", style: { "background-color": t.sunken, "border-color": t.conflict, opacity: 0.45 } },
  { selector: "node.preview-ghost", style: { "background-color": t.approvedSoft, "border-color": t.accent, "border-style": "dashed", "border-width": 2, opacity: 0.8 } },
  { selector: "edge.preview-fade", style: { opacity: 0.12 } },
  { selector: "edge.human", style: { "line-style": "dashed", "line-color": t.duplicate } },
  { selector: "edge.preview-ghost", style: { "line-style": "dashed", "line-color": t.accent, opacity: 0.7, width: 2 } },
];


function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

const COSE = {
  name: "cose",
  animate: false,
  nodeRepulsion: () => 4500,
  idealEdgeLength: () => 70,
  nodeOverlap: 20,
  componentSpacing: 70,
  gravity: 1,
  padding: 24,
} as const;

// Below this zoom the IDs are too small to read.
const READABLE_ZOOM = 0.75;

/** Show the whole map if it fits at a readable size. */
function openReadable(instance: Core): void {
  instance.fit(undefined, 48);

  if (instance.zoom() >= READABLE_ZOOM) return;

  const linked = instance.nodes().filter(
    (node) => node.connectedEdges().nonempty(),
  );

  instance.zoom(READABLE_ZOOM);
  instance.center(linked.nonempty() ? linked : instance.nodes());
}

/** Arrange connected requirements together and loose requirements in a grid. */
function layOutFresh(instance: Core): void {
  const linked = instance.nodes().filter(
    (node) => node.connectedEdges().nonempty(),
  );

  const loose = instance.nodes().difference(linked);

  if (linked.nonempty()) {
    linked
      .union(linked.connectedEdges())
      .layout({ ...COSE, randomize: true })
      .run();
  }

  if (loose.empty()) return;

  const box = linked.nonempty()
    ? linked.boundingBox()
    : { x1: 0, y2: -60, w: 0 };

  const cols = Math.max(4, Math.floor(Math.max(box.w, 560) / 104));
  const rows = Math.ceil(loose.length / cols);

  loose
    .sort((a, b) =>
      String(a.data("label")).localeCompare(String(b.data("label"))),
    )
    .layout({
      name: "grid",
      animate: false,
      cols,
      avoidOverlap: true,
      boundingBox: {
        x1: box.x1,
        y1: box.y2 + 70,
        w: cols * 104,
        h: rows * 50,
      },
    })
    .run();
}

export function GraphCanvas({ nodes, edges, pulsing, focusId, focusDepth, onSelect, onMoved, preview = null, onHover, groupOf = null }: GraphCanvasProps) {
  const container = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const callbacks = useRef({ onSelect, onMoved, onHover });
  callbacks.current = { onSelect, onMoved, onHover };

  useEffect(() => {
    if (!container.current) return;
    const instance = cytoscape({
      container: container.current,
      style: graphStyle(readTokens()),
      wheelSensitivity: 0.3,
      textureOnViewport: true,
      hideEdgesOnViewport: true,
      minZoom: 0.1,
      maxZoom: 3,
    });

    instance.on("tap", "node", (event) => {
      const node = event.target;
      if (node.hasClass("preview-ghost") || node.hasClass("cluster")) return;
      callbacks.current.onSelect(node.id());
    });

    instance.on("tap", (event) => {
      if (event.target === instance) callbacks.current.onSelect(null);
    });

    instance.on("mouseover", "node", (event) => {
      const node = event.target;
      if (node.hasClass("preview-ghost") || node.hasClass("cluster")) {
        callbacks.current.onHover?.(null);
        return;
      }

      callbacks.current.onHover?.(node.id());

      instance.batch(() => {
        instance.elements().removeClass("hovered hover-edge hover-dim");
        node.addClass("hovered");
        node.closedNeighborhood().addClass("hover-edge");
        instance.elements().difference(node.closedNeighborhood()).addClass("hover-dim");
      });
    });

    instance.on("mouseout", "node", () => {
      callbacks.current.onHover?.(null);
      instance.elements().removeClass("hovered hover-edge hover-dim");
    });

    instance.on("dragfree", "node", (event) => {
      const node = event.target;
      if (node.hasClass("preview-ghost") || node.hasClass("cluster")) return;
      const { x, y } = node.position();
      callbacks.current.onMoved?.([{ requirement_id: node.id(), x, y }]);
    });

    cy.current = instance;
    return () => {
      instance.destroy();
      cy.current = null;
    };
  }, []);

  // Data: add, change and remove by id — never rebuild.
  useEffect(() => {
    const instance = cy.current;
    if (!instance) return;
    const wanted = toElements(nodes, edges, preview, groupOf);
    const wantedIds = new Set(wanted.map((element) => String(element.data.id)));
    const firstPaint = instance.elements().empty();
    const unplaced: string[] = [];
    instance.batch(() => {
      instance.elements().forEach((element) => {
        if (!wantedIds.has(element.id())) element.remove();
      });
      for (const element of wanted) {
        const id = String(element.data.id);
        const existing = instance.getElementById(id);
        if (existing.nonempty()) {
          if (existing.isNode() && existing.data("parent") !== element.data.parent) {
            existing.move({ parent: (element.data.parent as string | undefined) ?? null });
          }
          existing.data(element.data);
          existing.classes(element.classes ?? "");
          if (element.position && !existing.grabbed()) existing.position(element.position);
        } else {
          instance.add(element);
          const overlay = /preview-ghost|cluster/.test(String(element.classes));
          if (element.group === "nodes" && !element.position && !overlay) {
            unplaced.push(id);
          }
        }
      }
    });
    const draft = preview?.ghostNode ? instance.getElementById(preview.ghostNode.id) : null;
    if (draft && draft.nonempty()) {
      // A draft sits beside the requirements it would touch.
      const near = draft.neighborhood("node");
      const box = (near.nonempty() ? near : instance.nodes()).boundingBox();
      draft.position({ x: box.x2 + 120, y: (box.y1 + box.y2) / 2 });
    }
    if (unplaced.length === 0) {
      // A saved map opens framed the same way a new one does, not at the library's default view.
      if (firstPaint && nodes.length > 0) openReadable(instance);
      return;
    }
    // Lay out only what nobody has placed: everything when the map is new, else just the newcomers
    // in a grid beside the existing layout. The result is saved so every viewer sees the same map.
    const fresh = unplaced.length === nodes.length;
    const placing = new Set(unplaced);
    const targets = instance.nodes().filter((node) => placing.has(node.id()));
    if (fresh && instance.nodes(".cluster").empty()) {
      layOutFresh(instance);
    } else if (fresh) {
      instance.layout({ ...COSE, randomize: true }).run();
    } else {
      const box = instance.nodes().difference(targets).boundingBox();
      targets
        .layout({
          name: "grid",
          animate: false,
          boundingBox: { x1: box.x2 + 80, y1: box.y1, w: 300, h: Math.max(200, box.h) },
        })
        .run();
    }
    if (fresh) openReadable(instance);
    callbacks.current.onMoved?.(
      targets.nodes().map((node) => ({ requirement_id: node.id(), ...node.position() })),
    );
  }, [nodes, edges, preview, groupOf]);

  // Pulses and focus are classes on what is already drawn.
  useEffect(() => {
    const instance = cy.current;
    if (!instance) return;
    instance.batch(() => {
      instance.elements().removeClass("pulse faded");
      instance.elements().filter((element) => pulsing.has(element.id())).addClass("pulse");
      if (focusId) {
        const focus = instance.getElementById(focusId);
        if (focus.nonempty()) {
          let near = focus.closedNeighborhood();
          if (focusDepth === 2) near = near.closedNeighborhood();
          instance.elements().difference(near).addClass("faded");
          focus.select();
        }
      }
    });
  }, [pulsing, focusId, focusDepth, nodes, edges]);

  const zoomBy = (factor: number) => {
    const instance = cy.current;
    if (!instance) return;
    const level = Math.min(instance.maxZoom(), Math.max(instance.minZoom(), instance.zoom() * factor));
    const centre = { x: instance.width() / 2, y: instance.height() / 2 };
    if (prefersReducedMotion()) instance.zoom({ level, renderedPosition: centre });
    else instance.animate({ zoom: { level, renderedPosition: centre } }, { duration: 180 });
  };
  const fitAll = () => {
    const instance = cy.current;
    if (!instance) return;
    if (prefersReducedMotion()) instance.fit(undefined, 48);
    else instance.animate({ fit: { eles: instance.elements(), padding: 48 } }, { duration: 240 });
  };

  return (
    <div className="graph-frame">
      <div
        ref={container}
        className="graph-canvas"
        role="img"
        aria-label={`Requirements map: ${nodes.length} requirements, ${edges.length} relationships. The table view lists the same data.`}
      />
      <div className="graph-controls" role="group" aria-label="Map view">
        <button type="button" className="graph-control" aria-label="Zoom in" onClick={() => zoomBy(1.25)}>
          <span aria-hidden="true">+</span>
        </button>
        <button type="button" className="graph-control" aria-label="Zoom out" onClick={() => zoomBy(0.8)}>
          <span aria-hidden="true">−</span>
        </button>
        <button type="button" className="graph-control graph-control-fit" onClick={fitAll}>
          Fit
        </button>
      </div>
    </div>
  );
}
