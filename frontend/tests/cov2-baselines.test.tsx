// Coverage for baselines (US-40, US-41): freezing with and without a note, exports and their
// failures, and the comparison's loading, failed, empty and full states.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import { ApiError } from "../src/api/client";
import type { Baseline } from "../src/features/baselines/api";
import { BaselineList } from "../src/features/baselines/BaselineList";
import { CompareView } from "../src/features/baselines/CompareView";
import { myPermissions } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

const download = vi.hoisted(() => ({ fn: vi.fn() }));
vi.mock("../src/api/download", () => ({ apiDownload: download.fn }));

beforeEach(() => {
  download.fn.mockReset();
  download.fn.mockResolvedValue(undefined);
});
afterEach(() => vi.unstubAllGlobals());

const at = { route: "/w/w1/p/p1/baselines", path: "/w/:workspaceId/p/:projectId/baselines" };

const baseline = (id: string, overrides: Partial<Baseline> = {}): Baseline => ({
  id,
  project_id: "p1",
  label: `v${id}`,
  note: null,
  baseline_revision: 1,
  requirement_count: 10,
  created_by: null,
  created_by_name: null,
  created_at: "2027-01-01T00:00:00Z",
  ...overrides,
});

const OPEN_ITEMS = { counts: {}, baseline_revision: 1, baseline_label: null };

describe("BaselineList", () => {
  it("freezes a baseline, with and without a note, and reports failures", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/me/permissions": myPermissions(["baseline.manage"]),
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/open-items": OPEN_ITEMS,
      "POST /api/v1/projects/p1/baselines": baseline("2", { label: "v2", requirement_count: 12 }),
    });
    const { user } = renderWithProviders(<BaselineList />, at);
    expect(await screen.findByText("No baselines yet.")).toBeInTheDocument();
    const form = await screen.findByRole("form", { name: "Freeze a baseline" });

    await user.type(within(form).getByRole("textbox", { name: "Label" }), "   ");
    fireEvent.submit(form);
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await user.type(within(form).getByRole("textbox", { name: "Label" }), "v2");
    await user.click(within(form).getByRole("button", { name: "Freeze baseline" }));
    expect(await screen.findByText("Baseline v2 frozen with 12 requirements")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ label: "v2" });
    expect(within(form).getByRole("textbox", { name: "Label" })).toHaveValue("");

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(JSON.stringify({ error: { code: "dup", message: "Label taken" } }), { status: 409 });
      }
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["baseline.manage"])));
      if (path.endsWith("/open-items")) return new Response(JSON.stringify(OPEN_ITEMS));
      return new Response("[]");
    });
    await user.type(within(form).getByRole("textbox", { name: "Label" }), "v2");
    await user.type(within(form).getByRole("textbox", { name: "Note" }), "Client sign-off");
    await user.click(within(form).getByRole("button", { name: "Freeze baseline" }));
    expect(await screen.findByText("Label taken")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return new Response("garbled", { status: 200 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["baseline.manage"])));
      if (path.endsWith("/open-items")) return new Response(JSON.stringify(OPEN_ITEMS));
      return new Response("[]");
    });
    await user.click(within(form).getByRole("button", { name: "Freeze baseline" }));
    expect(await screen.findByText("Could not freeze the baseline")).toBeInTheDocument();
  });

  it("lists baselines with notes and exports each, reporting failed downloads", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/baselines": [
        baseline("1", { note: "First cut", created_by_name: "Riya" }),
        baseline("2"),
      ],
      "GET /api/v1/projects/p1/open-items": OPEN_ITEMS,
    });
    const { user } = renderWithProviders(<BaselineList />, at);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByText("First cut")).toBeInTheDocument();
    expect(screen.getByText("Riya")).toBeInTheDocument();
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Freeze a baseline" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Export v1 as DOCX" }));
    expect(download.fn).toHaveBeenCalledWith("/baselines/1/export", "srs-v1.docx", { format: "docx" });

    download.fn.mockRejectedValueOnce(new ApiError(403, "forbidden", "No export for you"));
    await user.click(screen.getByRole("button", { name: "Export v2 as PDF" }));
    expect(await screen.findByText("No export for you")).toBeInTheDocument();

    download.fn.mockRejectedValueOnce(new Error("offline"));
    await user.click(screen.getByRole("button", { name: "Export v2 as MD" }));
    expect(await screen.findByText("The download failed")).toBeInTheDocument();
  });
});

describe("CompareView", () => {
  it("asks for two different baselines", () => {
    mockApi({});
    const { rerender } = renderWithProviders(<CompareView base={null} target="b2" />);
    expect(screen.getByText("Choose two baselines to compare.")).toBeInTheDocument();
    rerender(<CompareView base="b1" target="b1" />);
    expect(screen.getByText("Choose two different baselines.")).toBeInTheDocument();
  });

  it("shows loading, then a failed comparison", async () => {
    mockApi({ "GET /api/v1/baselines/b1/compare/b2": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<CompareView base="b1" target="b2" />);
    expect(screen.getByText("Comparing…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The comparison could not be loaded.");
  });

  it("says None for empty groups", async () => {
    mockApi({
      "GET /api/v1/baselines/b1/compare/b2": {
        base: baseline("1"),
        target: baseline("2"),
        added: [],
        changed: [],
        removed: [],
        unchanged: 4,
      },
    });
    renderWithProviders(<CompareView base="b1" target="b2" />);
    const section = await screen.findByRole("region", { name: "v1 compared with v2" });
    expect(within(section).getAllByText("None")).toHaveLength(3);
    expect(within(section).getByText(/4 unchanged/)).toBeInTheDocument();
  });

  it("lists unnumbered additions, changes and removals", async () => {
    mockApi({
      "GET /api/v1/baselines/b1/compare/b2": {
        base: baseline("1"),
        target: baseline("2"),
        added: [{ requirement_id: "a", label: null, version: 1, state: "Approved", body: "New one" }],
        changed: [{ requirement_id: "c", label: null, from_version: 1, to_version: 2, before: "old words", after: "new words" }],
        removed: [
          { requirement_id: "r", label: null, version: 3, state: null, body: "Gone" },
          { requirement_id: "s", label: "REQ-9", version: 1, state: "Under_Review", body: "Moved back" },
        ],
        unchanged: 0,
      },
    });
    renderWithProviders(<CompareView base="b1" target="b2" />);
    expect(await screen.findByText("+ Unnumbered")).toBeInTheDocument();
    expect(screen.getByText("~ Unnumbered")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Changes to the requirement" })).toBeInTheDocument();
    expect(screen.getByText("− Unnumbered")).toBeInTheDocument();
    expect(screen.getByText(/\(now Under Review\)/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Gone").tagName).toBe("DEL"));
  });
});
