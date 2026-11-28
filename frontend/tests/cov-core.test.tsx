// Coverage for the app core and the map history / preview helpers (US-19, US-41, US-50, US-53).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiError, setAccessToken } from "../src/api/client";
import { apiDownload } from "../src/api/download";
import { ComingSoon } from "../src/app/ComingSoon";
import { createQueryClient } from "../src/app/queryClient";
import { VoteTally } from "../src/features/discussion/VoteTally";
import {
  DRAFT_NODE_ID,
  DRAFT_PREVIEW_KEY,
  draftOverlay,
  loadDraftPreview,
  overlayOf,
  saveDraftPreview,
  useGraphPreview,
  useHistoricMap,
  useRevisions,
  type GraphPreview,
} from "../src/features/map/history";
import { PreviewLayer, type Layers } from "../src/features/map/PreviewLayer";
import { mockApi, renderHook, renderWithProviders, screen, waitFor } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  setAccessToken(null);
});

describe("apiDownload", () => {
  beforeEach(() => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() }));
  });

  it("downloads through fetch with the bearer token and clicks a temporary link", async () => {
    setAccessToken("tok");
    const fetchMock = vi.fn(async () => new Response("csv", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);

    await apiDownload("/projects/p1/export", "out.csv", { format: "csv" });

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toContain("/api/v1/projects/p1/export?format=csv");
    expect(init.headers).toEqual({ Authorization: "Bearer tok" });
    expect(click).toHaveBeenCalledOnce();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:x");
    expect(document.querySelector("a[download]")).toBeNull();
  });

  it("sends no Authorization header when signed out", async () => {
    const fetchMock = vi.fn(async () => new Response("x", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    await apiDownload("/x", "x.txt");
    expect((fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1].headers).toEqual({});
  });

  it("raises the server's error code and message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ error: { code: "forbidden", message: "No" } }), { status: 403 })),
    );
    await expect(apiDownload("/x", "x")).rejects.toMatchObject({ status: 403, code: "forbidden", message: "No" });
  });

  it("falls back to a generic error when the body has no error details", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({}), { status: 500 })));
    await expect(apiDownload("/x", "x")).rejects.toMatchObject({
      code: "http_error",
      message: "The download failed",
    });
  });

  it("falls back to a generic error when the body is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 502 })));
    const error = await apiDownload("/x", "x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "http_error", message: "The download failed" });
  });
});

describe("createQueryClient", () => {
  it("never retries a 4xx and retries other failures twice", () => {
    const retry = createQueryClient().getDefaultOptions().queries?.retry as (
      count: number,
      error: unknown,
    ) => boolean;
    expect(retry(0, new ApiError(404, "not_found", "x"))).toBe(false);
    expect(retry(0, new ApiError(500, "boom", "x"))).toBe(true);
    expect(retry(0, new ApiError(399, "x", "x"))).toBe(true);
    expect(retry(1, new Error("network"))).toBe(true);
    expect(retry(2, new Error("network"))).toBe(false);
    expect(createQueryClient().getDefaultOptions().mutations?.retry).toBe(false);
  });
});

describe("App", () => {
  it("renders the router inside the providers", async () => {
    vi.resetModules();
    vi.doMock("../src/app/routes", () => ({
      routes: [{ path: "*", element: <p>routed</p> }],
    }));
    vi.doMock("../src/app/socket", () => ({
      RealtimeProvider: ({ children, token }: { children: ReactNode; token: string | null }) => (
        <div data-testid="rt" data-token={String(token)}>
          {children}
        </div>
      ),
    }));
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 401 })));
    const { default: App } = await import("../src/app/App");
    const { render } = await import("@testing-library/react");
    render(<App />);
    expect(await screen.findByText("routed")).toBeInTheDocument();
    expect(screen.getByTestId("rt")).toHaveAttribute("data-token", "null");
    vi.doUnmock("../src/app/routes");
    vi.doUnmock("../src/app/socket");
  });
});

describe("ComingSoon", () => {
  it("names the screen and the sprint it arrives in", () => {
    renderWithProviders(<ComingSoon title="Reports" sprint="Sprint 7" />);
    expect(screen.getByRole("heading", { name: "Reports" })).toBeInTheDocument();
    expect(screen.getByText("Arrives in Sprint 7.")).toBeInTheDocument();
  });
});

const PREVIEW: GraphPreview = {
  change_request_id: "cr1",
  number: 4,
  kind: "edit",
  requirement_id: "r1",
  report_id: null,
  checks_pending: true,
  stale: [],
  fading_edge_ids: ["e1"],
  glowing_edges: [{ source: "r1", target: "r2", kind: "conflict", labels: ["x"], reason: "y" }],
  affected_node_ids: ["r1"],
  removed_node_ids: ["r3"],
  sentences: ["It would resolve one conflict."],
};

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("map history", () => {
  it("loads the revisions, a frozen map and a change preview", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/graph/revisions": [{ id: null, label: "Now" }],
      "GET /api/v1/projects/p1/graph/revisions/s1": { snapshot_id: "s1" },
      "GET /api/v1/change-requests/cr1/graph-preview": PREVIEW,
    });
    const revisions = renderHook(() => useRevisions("p1"), { wrapper });
    const frozen = renderHook(() => useHistoricMap("p1", "s1"), { wrapper });
    const preview = renderHook(() => useGraphPreview("cr1"), { wrapper });
    const idle = renderHook(() => useHistoricMap("p1", null), { wrapper });
    await waitFor(() => expect(revisions.result.current.data).toEqual([{ id: null, label: "Now" }]));
    await waitFor(() => expect(frozen.result.current.data).toEqual({ snapshot_id: "s1" }));
    await waitFor(() => expect(preview.result.current.data?.number).toBe(4));
    expect(idle.result.current.fetchStatus).toBe("idle");
    expect(calls).toHaveLength(3);
  });

  it("turns a change preview into a canvas overlay", () => {
    const overlay = overlayOf(PREVIEW);
    expect([...overlay.fadingEdgeIds]).toEqual(["e1"]);
    expect(overlay.ghostEdges).toBe(PREVIEW.glowing_edges);
    expect([...overlay.affectedNodeIds]).toEqual(["r1"]);
    expect([...overlay.removedNodeIds]).toEqual(["r3"]);
  });

  it("draws a draft's likely relations as ghost edges from a ghost node", () => {
    const overlay = draftOverlay({
      projectId: "p1",
      findings: [
        { category: "Conflicting", requirement_id: "r1", label: "R-1" },
        { category: "Dependent", requirement_id: "r2", label: null },
        { category: "Ambiguous", requirement_id: "r3", label: "R-3" },
        { category: "Duplicate", requirement_id: null, label: null },
      ],
    });
    expect(overlay.ghostEdges).toEqual([
      { source: DRAFT_NODE_ID, target: "r1", kind: "conflict", labels: ["Draft", "R-1"], reason: "Likely conflicting (pre-flight)" },
      { source: DRAFT_NODE_ID, target: "r2", kind: "depends_on", labels: ["Draft", ""], reason: "Likely dependent (pre-flight)" },
    ]);
    expect([...overlay.affectedNodeIds]).toEqual(["r1", "r2", "r3"]);
    expect(overlay.ghostNode).toEqual({ id: DRAFT_NODE_ID, label: "Draft" });
  });

  it("keeps a draft per tab for its own project only", () => {
    sessionStorage.clear();
    expect(loadDraftPreview("p1")).toBeNull();
    expect(saveDraftPreview({ projectId: "p1", findings: [] })).toBe(true);
    expect(loadDraftPreview("p1")).toEqual({ projectId: "p1", findings: [] });
    expect(loadDraftPreview("p2")).toBeNull();
    sessionStorage.setItem(DRAFT_PREVIEW_KEY, "{not json");
    expect(loadDraftPreview("p1")).toBeNull();
    sessionStorage.clear();
  });

  it("reports when session storage is unavailable", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota");
    });
    expect(saveDraftPreview({ projectId: "p1", findings: [] })).toBe(false);
  });
});

const TALLY = { support: 3, oppose: 1, mine: null as "support" | "oppose" | null };

describe("VoteTally (US-53)", () => {
  const perms = (permissions: string[]) => ({
    "GET /api/v1/me/permissions": { permissions, protected_only: [], role: { name: "Stakeholder" } },
  });

  it("renders nothing until the tally loads", () => {
    mockApi({});
    const { container } = renderWithProviders(<VoteTally changeRequestId="cr1" />, {
      route: "/projects/p1/cr",
      path: "/projects/:projectId/cr",
    });
    expect(container.querySelector(".vote-tally")).toBeNull();
  });

  it("shows the tally as information only to someone who cannot vote", async () => {
    mockApi({ ...perms([]), "GET /api/v1/change-requests/cr1/votes": TALLY });
    renderWithProviders(<VoteTally changeRequestId="cr1" />);
    expect(await screen.findByText(/3 support · ▼ 1 oppose/)).toBeInTheDocument();
    expect(screen.getByText("(not a review; votes never decide)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Support/ })).not.toBeInTheDocument();
  });

  it("votes, takes a vote back and reports a failed vote", async () => {
    const { calls } = mockApi({
      ...perms(["req.vote"]),
      "GET /api/v1/change-requests/cr1/votes": { ...TALLY, mine: "support" },
      "DELETE /api/v1/change-requests/cr1/vote": { ...TALLY, mine: null },
      "PUT /api/v1/change-requests/cr1/vote": [409, { error: { code: "closed", message: "Voting closed" } }],
    });
    const { user } = renderWithProviders(<VoteTally changeRequestId="cr1" />, {
      route: "/projects/p1/cr",
      path: "/projects/:projectId/cr",
    });
    const support = await screen.findByRole("button", { name: /Support/ });
    expect(support).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /Oppose/ })).toHaveAttribute("aria-pressed", "false");

    await user.click(support);
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));

    await user.click(screen.getByRole("button", { name: /Oppose/ }));
    expect(await screen.findByText("Voting closed")).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT")!;
    expect(JSON.parse(String(put.body))).toEqual({ stance: "oppose" });
  });

  it("takes back an opposing vote and says so when a vote fails without a reason", async () => {
    const { calls, fetchMock } = mockApi({
      ...perms(["req.vote"]),
      "GET /api/v1/change-requests/cr1/votes": { ...TALLY, mine: "oppose" },
      "DELETE /api/v1/change-requests/cr1/vote": { ...TALLY, mine: null },
    });
    const { user } = renderWithProviders(<VoteTally changeRequestId="cr1" />, {
      route: "/projects/p1/cr",
      path: "/projects/:projectId/cr",
    });
    await user.click(await screen.findByRole("button", { name: /Oppose/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));

    // A reply that is not JSON fails outside the API error shape.
    fetchMock.mockImplementationOnce(async () => new Response("{not json", { status: 200 }));
    await user.click(screen.getByRole("button", { name: /Support/ }));
    expect(await screen.findByText("Could not vote")).toBeInTheDocument();
  });
});

const OPEN_CRS = {
  items: [
    { id: "cr1", key: "CR-1", requirement: { label: "R-1" } },
    { id: "cr2", key: "CR-2", requirement: { label: null } },
  ],
  total: 2,
  limit: 50,
  offset: 0,
};

function renderLayer(props: Partial<Parameters<typeof PreviewLayer>[0]> = {}) {
  const onLayers = vi.fn();
  const onChangeRequest = vi.fn();
  const onClearDraft = vi.fn();
  const layers: Layers = { baseline: true, proposed: true, preview: true };
  const view = renderWithProviders(
    <PreviewLayer
      projectId="p1"
      layers={layers}
      onLayers={onLayers}
      changeRequestId={null}
      onChangeRequest={onChangeRequest}
      draft={null}
      onClearDraft={onClearDraft}
      readOnly={false}
      {...props}
    />,
  );
  return { ...view, onLayers, onChangeRequest, onClearDraft };
}

describe("PreviewLayer (US-50)", () => {
  it("toggles a layer and lists the open change requests to preview", async () => {
    mockApi({ "GET /api/v1/projects/p1/change-requests": OPEN_CRS });
    const { user, onLayers, onChangeRequest } = renderLayer();
    await user.click(screen.getByRole("button", { name: "Baseline" }));
    expect(onLayers).toHaveBeenCalledWith({ baseline: false, proposed: true, preview: true });

    const select = screen.getByRole("combobox", { name: /Preview/ });
    await screen.findByRole("option", { name: "CR-1 on R-1" });
    expect(screen.getByRole("option", { name: "CR-2 on a requirement" })).toBeInTheDocument();
    await user.selectOptions(select, "cr2");
    expect(onChangeRequest).toHaveBeenLastCalledWith("cr2");
    await user.selectOptions(select, "");
    expect(onChangeRequest).toHaveBeenLastCalledWith(null);
  });

  it("shows what a chosen change request would do", async () => {
    mockApi({
      "GET /api/v1/projects/p1/change-requests": OPEN_CRS,
      "GET /api/v1/change-requests/cr1/graph-preview": PREVIEW,
    });
    renderLayer({ changeRequestId: "cr1" });
    expect(await screen.findByText("It would resolve one conflict.")).toBeInTheDocument();
    expect(screen.getByText("The ghost edges appear when the checks finish.")).toBeInTheDocument();
  });

  it("omits the pending-checks note once the checks finished", async () => {
    mockApi({
      "GET /api/v1/projects/p1/change-requests": OPEN_CRS,
      "GET /api/v1/change-requests/cr1/graph-preview": { ...PREVIEW, checks_pending: false },
    });
    renderLayer({ changeRequestId: "cr1" });
    expect(await screen.findByText("It would resolve one conflict.")).toBeInTheDocument();
    expect(screen.queryByText(/ghost edges appear/)).not.toBeInTheDocument();
  });

  it("offers the composer's draft, counts its requirements and clears it", async () => {
    mockApi({ "GET /api/v1/projects/p1/change-requests": OPEN_CRS });
    const draft = {
      projectId: "p1",
      findings: [
        { category: "Conflicting", requirement_id: "r1", label: "R-1" },
        { category: "Duplicate", requirement_id: "r2", label: "R-2" },
        { category: "Ambiguous", requirement_id: null, label: null },
      ],
    };
    const { user, onClearDraft, onChangeRequest } = renderLayer({ draft });
    const select = screen.getByRole("combobox", { name: /Preview/ });
    expect(select).toHaveValue("draft");
    expect(screen.getByText(/would relate to 2 requirements/)).toBeInTheDocument();
    await user.selectOptions(select, "draft");
    expect(onChangeRequest).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Clear the draft" }));
    expect(onClearDraft).toHaveBeenCalledOnce();
  });

  it("says 'requirement' for a draft relating to one", () => {
    mockApi({});
    renderLayer({
      draft: { projectId: "p1", findings: [{ category: "Conflicting", requirement_id: "r1", label: null }] },
    });
    expect(screen.getByText(/would relate to 1 requirement \(likely/)).toBeInTheDocument();
  });

  it("prefers a chosen change request over the draft", async () => {
    mockApi({ "GET /api/v1/projects/p1/change-requests": OPEN_CRS });
    renderLayer({ changeRequestId: "cr1", draft: { projectId: "p1", findings: [] } });
    expect(screen.queryByRole("button", { name: "Clear the draft" })).not.toBeInTheDocument();
    expect(screen.queryByText(/would relate to/)).not.toBeInTheDocument();
  });

  it("has no preview over a frozen map", () => {
    mockApi({});
    renderLayer({ readOnly: true });
    expect(screen.getByRole("button", { name: "Preview" })).toBeDisabled();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("hides the preview source while the preview layer is off", () => {
    mockApi({});
    renderLayer({ layers: { baseline: true, proposed: false, preview: false } });
    expect(screen.getByRole("button", { name: "Proposed" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });
});
