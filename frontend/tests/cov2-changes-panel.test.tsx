// Coverage for the Changes panel beside the map (US-55, FR-95, FR-96): filters by person, kind,
// date, hovered node and time slider point, paging back, and the summary with its AI paragraph.
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import { ChangesPanel } from "../src/features/analytics/ChangesPanel";
import type { ChangeEvent, Summary } from "../src/features/analytics/changes";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const event = (id: string, overrides: Partial<ChangeEvent> = {}): ChangeEvent => ({
  id,
  at: "2026-11-20T10:00:00Z",
  revision: 4,
  kind: "added",
  sentence: `Change ${id}`,
  actor_id: "u1",
  actor_name: "Riya",
  node_ids: [`n${id}`],
  edge_ids: [`e${id}`],
  backfilled: false,
  ...overrides,
});

const summary = (overrides: Partial<Summary> = {}): Summary => ({
  since: null,
  until: "2026-11-21T00:00:00Z",
  since_label: "your last visit",
  counts: {},
  count_lines: [],
  highlights: [],
  total_events: 0,
  markdown: "# Changes",
  narrative: null,
  narrative_status: "not_requested",
  ...overrides,
});

function renderPanel(
  routes: Record<string, unknown>,
  props: Partial<{ untilRevision: number | null; hoveredNode: string | null }> = {},
) {
  const onSelect = vi.fn();
  const api = mockApi({
    "PUT /api/v1/projects/p1/changes/seen": { seen_at: "2026-11-21T00:00:00Z", previous: null },
    "GET /api/v1/projects/p1/baselines": [],
    ...routes,
  });
  const view = renderWithProviders(
    <ChangesPanel
      projectId="p1"
      names={new Map([["u1", "Riya"]])}
      untilRevision={props.untilRevision ?? null}
      hoveredNode={props.hoveredNode ?? null}
      onSelect={onSelect}
    />,
  );
  return { ...api, ...view, onSelect };
}

describe("ChangesPanel list", () => {
  it("filters by person, kind and date, highlights a change and pages back", async () => {
    const { user, calls, onSelect } = renderPanel({
      "GET /api/v1/projects/p1/changes": { items: [event("1", { backfilled: true })], next_before: "c1" },
    });
    const item = await screen.findByRole("button", { name: /Change 1/ });
    expect(item).toHaveTextContent("(from the audit log)");
    await user.click(item);
    expect(onSelect).toHaveBeenCalledWith(["n1", "e1"]);

    await user.click(screen.getByRole("button", { name: "Older changes" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("before=c1"))).toBe(true));

    const filters = screen.getByRole("group", { name: "Filter changes" });
    await user.selectOptions(within(filters).getByRole("combobox", { name: "Person" }), "u1");
    await user.selectOptions(within(filters).getByRole("combobox", { name: "Kind" }), "Merged");
    fireEvent.change(within(filters).getByLabelText(/Since/), { target: { value: "2026-11-01" } });
    await waitFor(() =>
      expect(
        calls.some(
          (c) => c.path.includes("actor=u1") && c.path.includes("kind=merged") && c.path.includes("since=2026-11-01"),
        ),
      ).toBe(true),
    );
  });

  it("follows the hovered node and the slider, and says when nothing matches or loading failed", async () => {
    const first = renderPanel(
      { "GET /api/v1/projects/p1/changes": { items: [], next_before: null } },
      { hoveredNode: "r1", untilRevision: 3 },
    );
    expect(screen.getByText("Showing the changes of the requirement under the pointer.")).toBeInTheDocument();
    expect(screen.getByText("Up to the point chosen on the time slider.")).toBeInTheDocument();
    expect(await screen.findByText("No changes match.")).toBeInTheDocument();
    expect(first.calls.some((c) => c.path.includes("requirement=r1") && c.path.includes("until_revision=3"))).toBe(true);
    expect(screen.queryByRole("button", { name: "Older changes" })).not.toBeInTheDocument();
    first.unmount();

    renderPanel({ "GET /api/v1/projects/p1/changes": [500, { error: { code: "boom", message: "x" } }] });
    expect(await screen.findByRole("alert")).toHaveTextContent("The change log could not be loaded.");
  });
});

describe("ChangesPanel summary", () => {
  const LIST = { "GET /api/v1/projects/p1/changes": { items: [], next_before: null } };

  it("summarises since a baseline with an AI paragraph and copies it", async () => {
    const { user, calls } = renderPanel({
      ...LIST,
      "GET /api/v1/projects/p1/baselines": [
        {
          id: "b1",
          project_id: "p1",
          label: "v1.0",
          note: null,
          baseline_revision: 1,
          requirement_count: 3,
          created_by: null,
          created_by_name: null,
          created_at: "2026-11-01T00:00:00Z",
        },
      ],
      "POST /api/v1/projects/p1/changes/summary": summary({
        since_label: "baseline v1.0",
        count_lines: ["2 added", "1 merged"],
        highlights: [event("9", { sentence: "REQ-9 merged" })],
        narrative: { text: "Two requirements arrived.", ai: true, provider: "gemini", model: "m" },
        narrative_status: "ok",
      }),
    });
    // user-event installs its own clipboard; watch that one.
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    await user.selectOptions(await screen.findByRole("combobox", { name: /Summarise changes since/ }), "b1");
    await user.click(screen.getByRole("checkbox", { name: /add an AI/ }));
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText("2 added · 1 merged", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("REQ-9 merged")).toBeInTheDocument();
    expect(screen.getByText("Two requirements arrived.", { exact: false })).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      since_baseline_id: "b1",
      narrative: true,
    });

    await user.click(screen.getByRole("button", { name: "Copy as Markdown" }));
    expect(writeText).toHaveBeenCalledWith("# Changes");
    expect(await screen.findByText("Summary copied as Markdown")).toBeInTheDocument();
  });

  it("needs a date for a date start, and words missing or unavailable AI", async () => {
    const { user, calls, fetchMock } = renderPanel({
      ...LIST,
      "POST /api/v1/projects/p1/changes/summary": summary({ narrative_status: "no_model" }),
    });
    await user.selectOptions(screen.getByRole("combobox", { name: /Summarise changes since/ }), "date");
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "2026-11-10" } });
    await user.click(screen.getByRole("checkbox", { name: /add an AI/ }));
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText(/no counted changes/)).toBeInTheDocument();
    expect(screen.getByText(/No AI model is configured/)).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      since: new Date("2026-11-10").toISOString(),
      narrative: true,
    });

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response(JSON.stringify(summary({ narrative_status: "unavailable" })))
        : new Response(JSON.stringify(String(input).includes("baselines") ? [] : { items: [], next_before: null })),
    );
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText("The AI paragraph is not available right now.")).toBeInTheDocument();
  });

  it("summarises since the last visit, and reports a failed summary or copy", async () => {
    const { user, calls, fetchMock } = renderPanel({
      ...LIST,
      "POST /api/v1/projects/p1/changes/summary": [429, { error: { code: "quota", message: "Try later" } }],
    });
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("denied"));
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText("Try later")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      since_last_visit: true,
      narrative: false,
    });

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response("garbled", { status: 200 })
        : new Response(JSON.stringify(String(input).includes("baselines") ? [] : { items: [], next_before: null })),
    );
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText("Could not summarise")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response(JSON.stringify(summary({ narrative_status: "unavailable" })))
        : new Response(JSON.stringify(String(input).includes("baselines") ? [] : { items: [], next_before: null })),
    );
    await user.click(screen.getByRole("button", { name: "Summarise" }));
    expect(await screen.findByText(/no counted changes/)).toBeInTheDocument();
    expect(screen.queryByText("The AI paragraph is not available right now.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy as Markdown" }));
    expect(await screen.findByText("Copy is not available in this browser")).toBeInTheDocument();
  });
});

describe("useChanges", () => {
  it("leaves the revision out when no slider point is given", async () => {
    const { calls } = mockApi({ "GET /api/v1/projects/p1/changes": { items: [], next_before: null } });
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const { renderHook } = await import("@testing-library/react");
    const { useChanges } = await import("../src/features/analytics/changes");
    const client = new QueryClient();
    const { result } = renderHook(() => useChanges("p1", {}), {
      wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(calls[0].path).toBe("/api/v1/projects/p1/changes?limit=50");
  });
});
