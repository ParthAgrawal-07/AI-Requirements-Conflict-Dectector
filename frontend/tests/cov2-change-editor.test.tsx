// Coverage for the change editor (US-33, US-45, FR-98): the guard states, a refreshed requirement
// (blocked, or newer and rebased), deprecation, drafts, the issues it resolves and the pre-flight.
// The authoring aids have their own tests and are a stand-in here.
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import type { AuthoringPanelProps } from "../src/features/composer/AuthoringPanel";
import { ChangeEditor } from "../src/features/changes/ChangeEditor";
import { change } from "./change-fixtures";
import { myPermissions, page, requirementDetail } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/features/composer/AuthoringPanel", () => ({
  AuthoringPanel: ({ onUseWording }: AuthoringPanelProps) => (
    <button type="button" onClick={() => onUseWording("AI wording")}>
      use AI wording
    </button>
  ),
}));

afterEach(() => vi.unstubAllGlobals());

const PATH = "/w/:workspaceId/p/:projectId/changes/new";
const at = (query: string) => ({ route: `/w/w1/p/p1/changes/new${query}`, path: PATH });

const REQ = requirementDetail({ current_version: 2, body: "Sessions end after 30 minutes." });
const ISSUE = { id: "i12", number: 12, key: "ISS-12", title: "Timeouts conflict" };
const IMPACT = {
  requirement_id: "r1",
  label: "REQ-001",
  affected: [
    { requirement_id: "r2", label: "REQ-002", depth: 1, relation: "conflict", reason: "x", status: "confirmed", owner_id: null, stakeholder_group: null },
  ],
  owners: ["u-unknown"],
  stakeholder_groups: [],
  work_items: [],
};

function api(extra: Record<string, unknown> = {}) {
  return mockApi({
    "GET /api/v1/requirements/r1": REQ,
    "GET /api/v1/me/permissions": myPermissions(["rcr.open"]),
    "GET /api/v1/projects/p1/issues": page([ISSUE]),
    "GET /api/v1/requirements/r1/impact": IMPACT,
    "GET /api/v1/workspaces/w1/members": [],
    "POST /api/v1/requirements/r1/change-requests": [201, change({ id: "cr9", key: "RCR-9" })],
    ...extra,
  });
}

describe("ChangeEditor guards", () => {
  it("offers the requirement picker when opened from the change requests list", () => {
    mockApi({ "GET /api/v1/me/permissions": myPermissions(["rcr.open"]) });
    renderWithProviders(<ChangeEditor />, at(""));
    expect(screen.getByRole("heading", { name: "New change request" })).toBeInTheDocument();
    expect(screen.getByLabelText("Search requirements")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
  });

  it("says when the requirement could not be loaded", async () => {
    mockApi({
      "GET /api/v1/requirements/r1": [404, { error: { code: "not_found", message: "x" } }],
      "GET /api/v1/me/permissions": myPermissions(["rcr.open"]),
    });
    renderWithProviders(<ChangeEditor />, at("?requirement=r1"));
    expect(screen.getByText("Loading the requirement…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("This requirement could not be loaded.");
  });

  it("waits for the permissions once the requirement is in", async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) =>
        String(input).includes("/me/permissions")
          ? new Promise<Response>((resolve) => (release = resolve))
          : new Response(JSON.stringify(REQ)),
      ),
    );
    const { queryClient } = renderWithProviders(<ChangeEditor />, at("?requirement=r1"));
    await waitFor(() => expect(queryClient.getQueryData(["requirement", "r1"])).toBeDefined());
    expect(screen.getByText("Loading the requirement…")).toBeInTheDocument();
    release(new Response(JSON.stringify(myPermissions([]))));
    expect(await screen.findByRole("alert")).toHaveTextContent("Your role cannot propose changes");
  });

  it("refuses another project's requirement", async () => {
    api({ "GET /api/v1/requirements/r1": { ...REQ, project_id: "p2" } });
    renderWithProviders(<ChangeEditor />, at("?requirement=r1"));
    expect(await screen.findByRole("alert")).toHaveTextContent("This requirement belongs to another project.");
  });
});

describe("ChangeEditor form", () => {
  it("deprecates, saves a draft with toggled issues and reports failures", async () => {
    const { calls, fetchMock } = api({
      "GET /api/v1/requirements/r1": { ...REQ, source_req_id: null, is_protected: true },
    });
    const { user } = renderWithProviders(
      <Routes>
        <Route path={PATH} element={<ChangeEditor />} />
        <Route path="/w/:workspaceId/p/:projectId/changes/:id" element={<p>change page</p>} />
      </Routes>,
      { route: "/w/w1/p/p1/changes/new?requirement=r1&resolves=abc" },
    );
    const form = await screen.findByRole("form", { name: "Propose a change to the requirement" });
    await user.click(within(form).getByRole("radio", { name: "Deprecate" }));
    expect(within(form).getByText(/the requirement leaves the baseline when this merges/)).toBeInTheDocument();
    expect(within(form).queryByRole("button", { name: "use AI wording" })).not.toBeInTheDocument();

    const issue = await within(form).findByRole("checkbox", { name: /ISS-12/ });
    expect(issue).not.toBeChecked();
    await user.click(issue);
    const preflight = within(form).getByRole("region", { name: "Pre-flight" });
    expect(await within(preflight).findByText(/Resolves 1 issue$/)).toBeInTheDocument();
    expect(within(preflight).getByText(/1 affected requirement \(1 direct, 0 two steps away\)/)).toBeInTheDocument();
    expect(within(preflight).getByText(/Protected: a compliance reviewer must approve/)).toBeInTheDocument();
    expect(within(preflight).getByText(/a member/)).toBeInTheDocument();

    expect(within(form).getByRole("button", { name: "Save as draft" })).toBeDisabled();
    fireEvent.change(within(form).getByRole("textbox", { name: "Reason (required)" }), { target: { value: " Retired " } });
    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "stale", message: "Base moved on" } }), { status: 409 }),
    );
    await user.click(within(form).getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByText("Base moved on")).toBeInTheDocument();

    fetchMock.mockImplementationOnce(async () => new Response("garbled", { status: 200 }));
    await user.click(within(form).getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByText("Could not open the change request")).toBeInTheDocument();

    await user.click(within(form).getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByText("RCR-9 saved as a draft")).toBeInTheDocument();
    expect(screen.getByText("change page")).toBeInTheDocument();
    const posts = calls.filter((c) => c.method === "POST");
    expect(JSON.parse(String(posts[posts.length - 1].body))).toEqual({
      kind: "deprecate",
      reason: "Retired",
      base_version: 2,
      resolves: [12],
      draft: true,
    });
  });

  it("unchecks issues, keeps unlisted ones visible and uses the AI wording", async () => {
    api({ "GET /api/v1/requirements/r1/impact": { ...IMPACT, affected: [], owners: [] } });
    const { user } = renderWithProviders(<ChangeEditor />, at("?requirement=r1&resolves=12"));
    const form = await screen.findByRole("form", { name: "Propose a change to REQ-001" });
    const issue = await within(form).findByRole("checkbox", { name: /ISS-12/ });
    expect(issue).toBeChecked();
    await user.click(issue);
    expect(issue).not.toBeChecked();
    await user.click(issue);
    const preflight = within(form).getByRole("region", { name: "Pre-flight" });
    expect(await within(preflight).findByText(/the project's reviewers/)).toBeInTheDocument();
    expect(within(preflight).getByText(/0 affected requirements/)).toBeInTheDocument();

    await user.click(within(form).getByRole("radio", { name: "Deprecate" }));
    await user.click(within(form).getByRole("radio", { name: "Modify" }));
    await user.click(within(form).getByRole("button", { name: "use AI wording" }));
    expect(within(form).getByRole("textbox", { name: "Proposed text" })).toHaveValue("AI wording");
  });

  it("notes an issue it cannot check yet, or one that is not this requirement's", async () => {
    const first = api({ "GET /api/v1/projects/p1/issues": [500, { error: { code: "boom", message: "x" } }] });
    const view = renderWithProviders(<ChangeEditor />, at("?requirement=r1&resolves=40"));
    expect(await screen.findByText(/the issue list could not be loaded/)).toBeInTheDocument();
    view.unmount();
    expect(first.calls.length).toBeGreaterThan(0);

    api({ "GET /api/v1/requirements/r1/impact": [500, { error: { code: "boom", message: "x" } }] });
    const { user } = renderWithProviders(<ChangeEditor />, at("?requirement=r1&resolves=40&resolves=41"));
    expect(await screen.findByText(/not one of this requirement's open issues/)).toBeInTheDocument();
    const unlisted = screen.getByRole("checkbox", { name: /ISS-40/ });
    expect(await screen.findByText(/could not be worked out right now/)).toBeInTheDocument();
    await user.click(unlisted);
    expect(screen.queryByRole("checkbox", { name: /ISS-40/ })).not.toBeInTheDocument();
  });

  it("keeps the draft through a failed refresh, then rebases on a newer version", async () => {
    const { fetchMock } = api();
    const { user, queryClient } = renderWithProviders(<ChangeEditor />, at("?requirement=r1&resolves=12"));
    const form = await screen.findByRole("form", { name: "Propose a change to REQ-001" });
    fireEvent.change(within(form).getByRole("textbox", { name: "Proposed text" }), {
      target: { value: "Sessions end after 10 minutes." },
    });
    expect(await within(form).findByText(/Resolves 1 issue/)).toBeInTheDocument();

    const original = fetchMock.getMockImplementation();
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).endsWith("/requirements/r1")
        ? new Response(JSON.stringify({ error: { code: "boom", message: "x" } }), { status: 500 })
        : (original as NonNullable<typeof original>)(input, init),
    );
    await queryClient.refetchQueries({ queryKey: ["requirement", "r1"] });
    expect(await screen.findByText(/could not be refreshed/)).toBeInTheDocument();
    expect(within(form).getByRole("button", { name: "Open change request" })).toBeDisabled();
    expect(within(form).getByRole("textbox", { name: "Proposed text" })).toHaveValue("Sessions end after 10 minutes.");

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      String(input).endsWith("/requirements/r1")
        ? new Response(JSON.stringify({ ...REQ, current_version: 3, body: "Sessions end after 20 minutes." }))
        : (original as NonNullable<typeof original>)(input, init),
    );
    await queryClient.refetchQueries({ queryKey: ["requirement", "r1"] });
    const banner = await screen.findByText(/REQ-001 is at v3 now/);
    expect(banner).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Changes from v2 to v3" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Use v3 as the base" }));
    expect(screen.queryByText(/is at v3 now/)).not.toBeInTheDocument();
    expect(screen.getByText("(base v3)")).toBeInTheDocument();
  });

  it("resolves several issues", async () => {
    api({
      "GET /api/v1/projects/p1/issues": page([ISSUE, { ...ISSUE, id: "i13", number: 13, key: "ISS-13" }]),
    });
    const { user } = renderWithProviders(<ChangeEditor />, at("?requirement=r1&resolves=12"));
    await user.click(await screen.findByRole("checkbox", { name: /ISS-13/ }));
    expect(await screen.findByText(/Resolves 2 issues/)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /ISS-12/ }));
    expect(await screen.findByText(/Resolves 1 issue$/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /ISS-13/ })).toBeChecked();
  });
});
