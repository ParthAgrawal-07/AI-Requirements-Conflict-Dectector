// Coverage for the updated SRS screen (US-41, US-59, US-61): readiness and the override, the
// draft's review, fidelity gate, publish and discard, published versions, exports and comparison.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../src/api/client";
import type { Srs, SrsDetail, SrsSection } from "../src/features/srs/api";
import { ExcludedBanner } from "../src/features/srs/ExcludedBanner";
import { SectionReview } from "../src/features/srs/SectionReview";
import { SrsPage } from "../src/features/srs/SrsPage";
import { myPermissions } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

const download = vi.hoisted(() => ({ fn: vi.fn() }));
vi.mock("../src/api/download", () => ({ apiDownload: download.fn }));

beforeEach(() => {
  download.fn.mockReset();
  download.fn.mockResolvedValue(undefined);
});
afterEach(() => vi.unstubAllGlobals());

const at = { route: "/w/w1/p/p1/baselines/srs", path: "/w/:workspaceId/p/:projectId/baselines/srs" };

const section = (key: string, overrides: Partial<SrsSection> = {}): SrsSection => ({
  key,
  order: 1,
  title: `Section ${key}`,
  kind: "narrative",
  body: `Text of ${key}`,
  source: "llm",
  status: "pending",
  ai_pending: true,
  locked: false,
  regenerations: 0,
  instruction: null,
  note: null,
  llm_model: "gemini-2.5-flash",
  accepted_by: null,
  accepted_at: null,
  ...overrides,
});

const srs = (overrides: Partial<Srs> = {}): Srs => ({
  id: "s2",
  project_id: "p1",
  baseline_id: null,
  baseline_revision: 4,
  version_label: null,
  status: "draft",
  requirements: 12,
  sections_total: 2,
  sections_accepted: 2,
  override_reason: null,
  fidelity: null,
  llm_calls: 3,
  created_by: "u1",
  created_at: "2027-01-10T10:00:00Z",
  published_by: null,
  published_by_name: null,
  published_at: null,
  ...overrides,
});

const detail = (overrides: Partial<SrsDetail> = {}): SrsDetail => ({
  ...srs(),
  readiness: [],
  sections: [section("1.1_purpose", { status: "accepted", ai_pending: false })],
  ...overrides,
});

const PASSED = { passed: true, checked_at: "2027-01-10T10:00:00Z", requirements_checked: 12, failures: [] };
const FAILED = {
  passed: false,
  checked_at: "2027-01-10T10:00:00Z",
  requirements_checked: 12,
  failures: [{ code: "missing" as const, message: "REQ-004 is missing", section_key: null, label: "REQ-004" }],
};

const readiness = (ready: boolean) => ({
  baseline_id: null,
  baseline_revision: 4,
  requirements: 12,
  ready,
  checks: [
    { key: "open_questions", label: "Open questions", ok: true, count: 0, links: [] },
    {
      key: "open_issues",
      label: "Open issues",
      ok: ready,
      count: 1,
      links: [{ type: "issue", id: "i1", key: "ISS-1" }],
    },
    {
      key: "open_change_requests",
      label: "Open change requests",
      ok: ready,
      count: 1,
      links: [{ type: "change_request", id: "cr1", key: "CR-1" }],
    },
  ],
});

describe("ReadinessCard", () => {
  function api(ready: boolean, granted: string[], extra: Record<string, unknown> = {}) {
    return mockApi({
      "GET /api/v1/me/permissions": myPermissions(granted),
      "GET /api/v1/projects/p1/srs": [],
      "GET /api/v1/projects/p1/baselines": [
        {
          id: "b1",
          project_id: "p1",
          label: "v1.0",
          note: null,
          baseline_revision: 3,
          requirement_count: 10,
          created_by: null,
          created_by_name: null,
          created_at: "2027-01-01T00:00:00Z",
        },
      ],
      "GET /api/v1/projects/p1/srs/readiness": readiness(ready),
      ...extra,
    });
  }

  it("links blockers to issues and change requests, and reads another baseline", async () => {
    const { calls } = api(false, []);
    const { user } = renderWithProviders(<SrsPage />, at);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    const card = await screen.findByRole("region", { name: "Readiness" });
    expect(await within(card).findByRole("link", { name: "ISS-1" })).toHaveAttribute("href", "/w/w1/p/p1/issues/i1");
    expect(within(card).getByRole("link", { name: "CR-1" })).toHaveAttribute("href", "/w/w1/p/p1/changes/cr1");
    expect(within(card).queryByRole("button", { name: "Override with a reason…" })).not.toBeInTheDocument();

    await user.selectOptions(await within(card).findByRole("combobox"), "b1");
    await waitFor(() =>
      expect(calls.some((c) => c.path === "/api/v1/projects/p1/srs/readiness?baseline_id=b1")).toBe(true),
    );
    await user.selectOptions(within(card).getByRole("combobox"), "");
    expect(within(card).getByRole("combobox")).toHaveValue("");
  });

  it("generates a draft when ready and opens it", async () => {
    const created = detail({ id: "s9", sections: [section("1.1_purpose")] });
    const { calls } = api(true, ["srs.generate"], {
      "POST /api/v1/projects/p1/srs": created,
      "GET /api/v1/srs/s9": created,
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    const card = await screen.findByRole("region", { name: "Readiness" });
    await within(card).findByText(/No open issues on included requirements/);
    await waitFor(() => expect(within(card).getByRole("button", { name: "Generate draft" })).toBeEnabled());
    await user.click(within(card).getByRole("button", { name: "Generate draft" }));
    expect(await screen.findByRole("region", { name: "Review" })).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ baseline_id: null });
  });

  it("overrides with a reason, and reports a refused or unreadable start", async () => {
    const api1 = api(false, ["srs.publish"], {
      "POST /api/v1/projects/p1/srs": [409, { error: { code: "busy", message: "A draft is being written" } }],
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    const card = await screen.findByRole("region", { name: "Readiness" });
    await user.click(await within(card).findByRole("button", { name: "Override with a reason…" }));
    const reason = within(card).getByRole("textbox", { name: /Why generate now/ });
    await user.type(reason, "   ");
    await user.click(within(card).getByRole("button", { name: "Generate with open items" }));
    expect(api1.calls.some((c) => c.method === "POST")).toBe(false);

    await user.clear(reason);
    await user.type(reason, " Client deadline ");
    await user.click(within(card).getByRole("button", { name: "Generate with open items" }));
    expect(await screen.findByText("A draft is being written")).toBeInTheDocument();
    expect(JSON.parse(String(api1.calls.find((c) => c.method === "POST")?.body))).toEqual({
      baseline_id: null,
      override_reason: "Client deadline",
    });

    api1.fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Response("garbled", { status: 200 }) : new Response("[]"),
    );
    await user.click(within(card).getByRole("button", { name: "Generate with open items" }));
    expect(await screen.findByText("Could not start the draft")).toBeInTheDocument();

    await user.click(within(card).getByRole("button", { name: "Override with a reason…" }));
    expect(within(card).queryByRole("textbox")).not.toBeInTheDocument();
  });
});

describe("SrsPage draft gate", () => {
  function api(draft: SrsDetail, granted: string[], extra: Record<string, unknown> = {}) {
    return mockApi({
      "GET /api/v1/me/permissions": myPermissions(granted),
      "GET /api/v1/projects/p1/srs": [draft],
      "GET /api/v1/srs/s2": draft,
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/srs/readiness": readiness(true),
      ...extra,
    });
  }

  it("shows a generating draft with its override note, and waits for every section", async () => {
    api(
      detail({
        status: "generating",
        override_reason: "Client deadline",
        sections_accepted: 1,
        sections: [section("1.1_purpose", { status: "generating" })],
      }),
      ["srs.generate", "srs.publish"],
    );
    renderWithProviders(<SrsPage />, at);
    expect(await screen.findByText("Loading the draft…")).toBeInTheDocument();
    const review = await screen.findByRole("region", { name: "Review" });
    expect(within(review).getByText(/Fidelity: not run · the AI is writing the narrative…/)).toBeInTheDocument();
    expect(within(review).getByRole("note")).toHaveTextContent(
      "Generated with open items: Client deadline (Appendix B lists them).",
    );
    expect(await within(review).findByRole("button", { name: "Run fidelity check" })).toBeDisabled();
    expect(within(review).getByRole("button", { name: "Publish" })).toHaveAttribute(
      "title",
      "Accept every section first",
    );
    expect(within(review).getByText("Being written…")).toBeInTheDocument();
  });

  it("lists fidelity failures and asks for a passing check before publishing", async () => {
    const { calls } = api(detail({ fidelity: FAILED }), ["srs.generate", "srs.publish"], {
      "POST /api/v1/srs/s2/fidelity": PASSED,
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    const review = await screen.findByRole("region", { name: "Review" });
    expect(within(review).getByText(/Fidelity: failed/)).toBeInTheDocument();
    expect(within(review).getByRole("alert")).toHaveTextContent("REQ-004 is missing");
    expect(await within(review).findByRole("button", { name: "Publish" })).toHaveAttribute(
      "title",
      "Run a passing fidelity check first",
    );
    await user.click(within(review).getByRole("button", { name: "Run fidelity check" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/api/v1/srs/s2/fidelity")).toBe(true));
  });

  it("reports a failed fidelity run and a failed preview", async () => {
    api(detail(), ["srs.generate"], {
      "POST /api/v1/srs/s2/fidelity": [500, { error: { code: "boom", message: "The checker is down" } }],
    });
    download.fn.mockRejectedValueOnce(new Error("offline"));
    const { user } = renderWithProviders(<SrsPage />, at);
    const review = await screen.findByRole("region", { name: "Review" });
    await user.click(await within(review).findByRole("button", { name: "Run fidelity check" }));
    expect(await screen.findByText("The checker is down")).toBeInTheDocument();
    expect(within(review).queryByRole("button", { name: "Publish" })).not.toBeInTheDocument();

    await user.click(within(review).getByRole("button", { name: "Preview as Markdown" }));
    expect(download.fn).toHaveBeenCalledWith("/srs/s2/export", "srs-draft.md", { format: "md" });
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
  });

  it("publishes a passing draft and hides it", async () => {
    const draft = detail({ fidelity: PASSED });
    api(draft, ["srs.publish"], {
      "POST /api/v1/srs/s2/publish": { ...draft, status: "published", version_label: "v1.1" },
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    const review = await screen.findByRole("region", { name: "Review" });
    expect(within(review).getByText(/✓ Every baseline requirement appears once/)).toBeInTheDocument();
    const publish = await within(review).findByRole("button", { name: "Publish" });
    expect(publish).not.toHaveAttribute("title");
    expect(within(review).queryByRole("button", { name: "Discard draft" })).not.toBeInTheDocument();
    await user.click(publish);
    expect(await screen.findByText("SRS v1.1 published")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("region", { name: "Review" })).not.toBeInTheDocument());
  });

  it("reports a refused publish", async () => {
    api(detail({ fidelity: PASSED }), ["srs.publish"], {
      "POST /api/v1/srs/s2/publish": [409, { error: { code: "stale", message: "The baseline moved" } }],
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    expect(await screen.findByText("The baseline moved")).toBeInTheDocument();
  });

  it("discards the draft and goes back to readiness", async () => {
    const draft = detail();
    const api1 = api(draft, ["srs.generate"], {
      "POST /api/v1/srs/s2/discard": { ...draft, status: "discarded" },
    });
    const { user } = renderWithProviders(<SrsPage />, at);
    const discard = await screen.findByRole("button", { name: "Discard draft" });
    api1.fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input)).pathname;
      if (init?.method === "POST") return new Response(JSON.stringify({ ...draft, status: "discarded" }));
      if (path === "/api/v1/projects/p1/srs") return new Response("[]");
      if (path === "/api/v1/projects/p1/srs/readiness") return new Response(JSON.stringify(readiness(true)));
      if (path === "/api/v1/me/permissions") return new Response(JSON.stringify(myPermissions([])));
      return new Response("[]");
    });
    await user.click(discard);
    expect(await screen.findByRole("region", { name: "Readiness" })).toBeInTheDocument();
  });

  it("shows nothing for a draft that could not be read", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/srs": [srs()],
      "GET /api/v1/srs/s2": [500, { error: { code: "boom", message: "x" } }],
    });
    renderWithProviders(<SrsPage />, at);
    expect(await screen.findByText("Loading the draft…")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Loading the draft…")).not.toBeInTheDocument());
    expect(screen.queryByRole("region", { name: "Review" })).not.toBeInTheDocument();
  });
});

describe("Published versions", () => {
  const v1 = srs({ id: "s1", status: "published", version_label: "v1.0", published_at: null });
  const v2 = srs({
    id: "s3",
    status: "published",
    version_label: "v1.1",
    published_at: "2027-01-12T10:00:00Z",
    published_by_name: "Parth",
  });

  function api() {
    return mockApi({
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/srs": [v2, v1],
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/srs/readiness": readiness(true),
      "GET /api/v1/srs/s3/open-items": { counts: {}, baseline_revision: 4, baseline_label: null },
      "GET /api/v1/srs/s1/compare/s3": {
        base: v1,
        target: v2,
        sections: [
          { key: "1", title: "Purpose", change: "changed", before: "a", after: "b" },
          { key: "2", title: "Scope", change: "unchanged", before: "a", after: "a" },
        ],
        requirements: { added: [{ label: "REQ-9", body: "x" }], removed: [], changed: [] },
      },
    });
  }

  it("names the latest version, exports each one and reports a failed download", async () => {
    api();
    const { user } = renderWithProviders(<SrsPage />, at);
    const versions = await screen.findByRole("region", { name: "Published versions" });
    expect(screen.getByText(/SRS v1.1 published/)).toBeInTheDocument();
    expect(within(versions).getByText(/· Parth/)).toBeInTheDocument();
    expect(within(versions).getByText("—")).toBeInTheDocument();
    expect(await within(versions).findByText(/Nothing is left out\./)).toBeInTheDocument();

    const rows = within(versions).getAllByRole("row");
    await user.click(within(rows[2]).getByRole("button", { name: "DOCX" }));
    expect(download.fn).toHaveBeenCalledWith("/srs/s1/export", "srs-v1.0.docx", { format: "docx" });

    download.fn.mockRejectedValueOnce(new ApiError(403, "forbidden", "Not allowed to export"));
    await user.click(within(rows[1]).getByRole("button", { name: "PDF" }));
    expect(await screen.findByText("Not allowed to export")).toBeInTheDocument();

    download.fn.mockRejectedValueOnce(new Error("offline"));
    await user.click(within(rows[1]).getByRole("button", { name: "MD" }));
    expect(await screen.findByText("The download failed")).toBeInTheDocument();
  });

  it("leaves the date out for a version without one", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions([]),
      "GET /api/v1/projects/p1/srs": [v1],
      "GET /api/v1/projects/p1/baselines": [],
      "GET /api/v1/projects/p1/srs/readiness": readiness(true),
    });
    renderWithProviders(<SrsPage />, at);
    expect(await screen.findByText(/SRS v1.0 published\s*$/)).toBeInTheDocument();
  });

  it("compares two versions once both ends differ", async () => {
    const { calls } = api();
    const { user } = renderWithProviders(<SrsPage />, at);
    const versions = await screen.findByRole("region", { name: "Published versions" });
    const rows = within(versions).getAllByRole("row");
    await user.click(within(rows[2]).getByRole("radio", { name: "from" }));
    await user.click(within(rows[2]).getByRole("radio", { name: "to" }));
    expect(calls.some((c) => c.path.includes("/compare/"))).toBe(false);
    await user.click(within(rows[1]).getByRole("radio", { name: "to" }));
    expect(await within(versions).findByRole("heading", { name: "SRS v1.0 → v1.1" })).toBeInTheDocument();
    expect(within(versions).getByText("Requirements: 1 added · 0 changed · 0 removed")).toBeInTheDocument();
    expect(within(versions).getByText("Purpose: changed")).toBeInTheDocument();
    expect(within(versions).queryByText(/Scope/)).not.toBeInTheDocument();
  });
});

describe("ExcludedBanner", () => {
  it("counts what is left out in words and exports the template and open items", async () => {
    mockApi({
      "GET /api/v1/baselines/b1/open-items": {
        counts: { open_issues: 1, open_change_requests: 2, custom_thing: 4, open_findings: 0 },
        baseline_revision: 4,
        baseline_label: "v1.0",
      },
    });
    let finish: () => void = () => undefined;
    download.fn.mockImplementationOnce(() => new Promise<void>((resolve) => (finish = resolve)));
    const { user } = renderWithProviders(
      <ExcludedBanner openItemsPath="/baselines/b1/open-items" exportPath="/baselines/b1/export" name="srs-v1.0" />,
    );
    expect(screen.getByText(/Counting what is left out…/)).toBeInTheDocument();
    expect(
      await screen.findByText(/Not included: 1 open issue, 2 open change requests, 4 custom_thing/),
    ).toBeInTheDocument();

    const template = screen.getByRole("button", { name: "Template DOCX" });
    await user.click(template);
    expect(download.fn).toHaveBeenCalledWith("/baselines/b1/export", "srs-v1.0-template.docx", { format: "docx" });
    expect(template).toBeDisabled();
    finish();
    await waitFor(() => expect(template).toBeEnabled());

    download.fn.mockRejectedValueOnce(new ApiError(500, "boom", "Export failed on the server"));
    await user.click(screen.getByRole("button", { name: "Open items PDF" }));
    expect(download.fn).toHaveBeenCalledWith("/baselines/b1/open-items", "srs-v1.0-open-items.pdf", { format: "pdf" });
    expect(await screen.findByText("Export failed on the server")).toBeInTheDocument();

    download.fn.mockRejectedValueOnce(new Error("offline"));
    await user.click(screen.getByRole("button", { name: "Open items MD" }));
    expect(await screen.findByText("The download failed")).toBeInTheDocument();
  });
});

describe("SectionReview", () => {
  function renderReview(sections: SrsSection[], granted = ["srs.generate"], extra: Record<string, unknown> = {}) {
    const api = mockApi({ "GET /api/v1/me/permissions": myPermissions(granted), ...extra });
    const view = renderWithProviders(<SectionReview projectId="p1" srs={detail({ sections })} />);
    return { ...api, ...view };
  }

  it("opens the first section when none is pending, and marks each state", async () => {
    const { user } = renderReview([
      section("a", { status: "accepted", ai_pending: false, source: "template" }),
      section("b", { status: "generating" }),
      section("c", { locked: true, status: "accepted", source: "system", ai_pending: false }),
    ]);
    const nav = screen.getByRole("navigation", { name: "Sections" });
    expect(within(nav).getByRole("button", { name: /Section a/ })).toHaveAttribute("aria-current", "true");
    expect(within(nav).getByRole("button", { name: /Section b/ })).toHaveTextContent("… Section b (AI, not yet accepted) AI");
    expect(within(nav).getByRole("button", { name: /Section c/ })).toHaveTextContent("🔒");
    const a = screen.getByRole("article", { name: "Section a" });
    expect(within(a).getByText("Template")).toBeInTheDocument();
    expect(await within(a).findByRole("button", { name: "Edit" })).toBeInTheDocument();
    expect(within(a).queryByRole("button", { name: "Accept" })).not.toBeInTheDocument();

    await user.click(within(nav).getByRole("button", { name: /Section c/ }));
    const c = screen.getByRole("article", { name: "Section c" });
    expect(within(c).getByText(/inserted verbatim by the system/)).toBeInTheDocument();
    expect(within(c).queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("shows the edited badge and note, and no regeneration for references", async () => {
    const { user } = renderReview([
      section("d", { source: "edited", ai_pending: false, note: "Edited by Riya" }),
      section("1.4_references", { source: "template", ai_pending: false }),
    ]);
    expect(screen.getByRole("button", { name: /Section d/ })).toHaveTextContent("●");
    const d = screen.getByRole("article", { name: "Section d" });
    expect(within(d).getByText("Edited")).toBeInTheDocument();
    expect(within(d).getByText("Edited by Riya")).toBeInTheDocument();
    expect(await within(d).findByRole("button", { name: "Accept" })).toBeInTheDocument();
    expect(within(d).queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Section 1.4_references/ }));
    const refs = screen.getByRole("article", { name: "Section 1.4_references" });
    expect(within(refs).queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();
  });

  it("edits a section, cancels, saves and reports a failed save", async () => {
    const { user, calls, fetchMock } = renderReview([section("a")], ["srs.generate"], {
      "PATCH /api/v1/srs/s2/sections/a": detail({ sections: [section("a", { status: "accepted" })] }),
    });
    const a = screen.getByRole("article", { name: "Section a" });
    await user.click(await within(a).findByRole("button", { name: "Edit" }));
    const text = within(a).getByRole("textbox", { name: "Section text (Markdown)" });
    await user.clear(text);
    expect(within(a).getByRole("button", { name: "Save and accept" })).toBeDisabled();
    await user.click(within(a).getByRole("button", { name: "Cancel" }));
    expect(within(a).queryByRole("textbox", { name: "Section text (Markdown)" })).not.toBeInTheDocument();

    await user.click(within(a).getByRole("button", { name: "Edit" }));
    await user.type(within(a).getByRole("textbox", { name: "Section text (Markdown)" }), "New text");
    await user.click(within(a).getByRole("button", { name: "Save and accept" }));
    await waitFor(() => expect(within(a).queryByRole("textbox", { name: "Section text (Markdown)" })).not.toBeInTheDocument());
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")?.body))).toEqual({
      action: "edit",
      body: "New text",
    });

    fetchMock.mockImplementation(async () => new Response("garbled", { status: 200 }));
    await user.click(within(a).getByRole("button", { name: "Accept" }));
    expect(await screen.findByText("Could not save it")).toBeInTheDocument();
  });

  it("regenerates with an instruction and reports a refusal", async () => {
    const { user, calls } = renderReview([section("a")], ["srs.generate"], {
      "PATCH /api/v1/srs/s2/sections/a": [429, { error: { code: "quota", message: "Try again later" } }],
    });
    const a = screen.getByRole("article", { name: "Section a" });
    await user.type(await within(a).findByRole("textbox", { name: "Instruction for the regeneration" }), "shorter");
    await user.click(within(a).getByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText("Try again later")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")?.body))).toEqual({
      action: "regenerate",
      instruction: "shorter",
    });
  });

  it("shows nothing to review without sections", () => {
    mockApi({ "GET /api/v1/me/permissions": myPermissions([]) });
    renderWithProviders(<SectionReview projectId="p1" srs={detail({ sections: [] })} />);
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
  });
});
