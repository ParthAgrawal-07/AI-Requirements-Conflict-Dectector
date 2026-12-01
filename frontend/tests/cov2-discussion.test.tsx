// Coverage for a requirement's discussion (US-53): votes with reasons and withdrawal, person
// links both ways and their removal, the comment thread, watching, and every failure message.
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";
import type { Link, Social } from "../src/features/discussion/api";
import { DiscussionPanel } from "../src/features/discussion/DiscussionPanel";
import { WatchButton } from "../src/features/discussion/WatchButton";
import { graphNode, myPermissions } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const link = (id: string, overrides: Partial<Link> = {}): Link => ({
  id,
  source_id: "r1",
  source_label: null,
  target_id: "r2",
  target_label: null,
  kind: "depends_on",
  direction: "outgoing",
  note: null,
  created_by: null,
  created_by_name: null,
  created_at: "2026-11-01T00:00:00Z",
  found_by: "person",
  ...overrides,
});

const social = (overrides: Partial<Social> = {}): Social => ({
  requirement_id: "r1",
  comments: 1,
  votes: { support: 1, oppose: 1, mine: "support", decides: false, votes: [
    { user_id: "u1", user_name: null, stance: "oppose", reason: "Too strict" },
    { user_id: "u2", user_name: "Riya", stance: "support", reason: "Needed for audit" },
    { user_id: "u3", user_name: "Meera", stance: "support", reason: null },
  ] },
  watching: false,
  links: [],
  ...overrides,
});

const GRAPH = {
  project_id: "p1",
  revision: 1,
  nodes: [graphNode("r1"), graphNode("r2"), graphNode("r3", { label: null })],
  edges: [],
};

function renderPanel(routes: Record<string, unknown>, granted: string[], label: string | null = "REQ-1") {
  const api = mockApi({
    "GET /api/v1/requirements/r1/social": social(),
    "GET /api/v1/me/permissions": myPermissions(granted),
    "GET /api/v1/projects/p1/graph": GRAPH,
    "GET /api/v1/requirements/r1/watch": { watching: false, watchers: 0 },
    ...routes,
  });
  return { ...api, ...renderWithProviders(<DiscussionPanel projectId="p1" requirementId="r1" label={label} />) };
}

describe("DiscussionPanel", () => {
  it("says when the discussion could not be loaded", async () => {
    renderPanel({ "GET /api/v1/requirements/r1/social": [500, { error: { code: "boom", message: "x" } }] }, []);
    expect(await screen.findByRole("alert")).toHaveTextContent("The discussion could not be loaded.");
  });

  it("shows reasons, votes with a reason, withdraws and reports failed votes", async () => {
    const { user, calls, fetchMock } = renderPanel(
      { "PUT /api/v1/requirements/r1/vote": [409, { error: { code: "closed", message: "Voting closed" } }] },
      ["req.vote"],
    );
    const reasons = await screen.findByRole("list", { name: "Reasons" });
    expect(within(reasons).getByText(/▼ A former member: Too strict/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "▲ Support" })).toHaveAttribute("aria-pressed", "true");

    await user.type(screen.getByLabelText("Reason for your vote (optional)"), "  Needed  ");
    await user.click(screen.getByRole("button", { name: "▼ Oppose" }));
    expect(await screen.findByText("Voting closed")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PUT")?.body))).toEqual({ stance: "oppose", reason: "Needed" });

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "DELETE") return new Response(JSON.stringify(social().votes));
      if (init?.method === "PUT") return new Response("garbled", { status: 200 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["req.vote"])));
      if (path.endsWith("/graph")) return new Response(JSON.stringify(GRAPH));
      if (path.endsWith("/watch")) return new Response(JSON.stringify({ watching: false, watchers: 0 }));
      return new Response(JSON.stringify(social()));
    });
    await user.click(screen.getByRole("button", { name: "▲ Support" }));
    expect(await screen.findByText("Could not vote")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Withdraw" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(true));
    await waitFor(() => expect(screen.getByLabelText("Reason for your vote (optional)")).toHaveValue(""));
    await user.click(screen.getByRole("button", { name: "▲ Support" }));
    const puts = fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT");
    await waitFor(() => expect(JSON.parse(String(puts[puts.length - 1][1]?.body))).toEqual({ stance: "support" }));
    expect(screen.getByText(/▲ Riya: Needed for audit/)).toBeInTheDocument();
  });

  it("hides the vote buttons from a reader and shows no reasons list without reasons", async () => {
    renderPanel(
      {
        "GET /api/v1/requirements/r1/social": social({
          votes: { support: 0, oppose: 0, mine: null, decides: false, votes: [] },
        }),
      },
      [],
    );
    expect(await screen.findByLabelText("0 support, 0 oppose")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Reasons" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "▲ Support" })).not.toBeInTheDocument();
  });

  it("words links both ways, adds and removes them, and reports failures", async () => {
    const { user, calls, fetchMock } = renderPanel(
      {
        "GET /api/v1/requirements/r1/social": social({
          links: [
            link("l1", { created_by_name: "Riya" }),
            link("l2", { direction: "incoming", kind: "refines" }),
            link("l3", { target_label: "REQ-2", kind: "related_to", source_label: "REQ-1" }),
          ],
        }),
        "POST /api/v1/requirements/r1/links": [409, { error: { code: "dup", message: "Already linked" } }],
        "DELETE /api/v1/requirements/r1/links/l1": [204, null],
      },
      ["req.link"],
      null,
    );
    const list = await screen.findByRole("list", { name: "Links" });
    expect(within(list).getByText(/This depends on a requirement/)).toBeInTheDocument();
    expect(within(list).getByText(/· Riya/)).toBeInTheDocument();
    expect(within(list).getByText(/A requirement refines this one/)).toBeInTheDocument();
    expect(within(list).getByText(/This is related to REQ-2/)).toBeInTheDocument();

    const form = await screen.findByRole("form", { name: "Add a link" });
    fireEvent.submit(form);
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    const target = within(form).getByRole("combobox", { name: "Other requirement" });
    expect(await within(target).findByRole("option", { name: "R2" })).toBeInTheDocument();
    expect(within(target).getAllByRole("option")).toHaveLength(2);
    await user.selectOptions(within(form).getByRole("combobox", { name: "Relation" }), "refines");
    await user.selectOptions(target, "r2");
    await user.click(within(form).getByRole("button", { name: "Link" }));
    expect(await screen.findByText("Already linked")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ target_id: "r2", kind: "refines" });

    await user.click(within(list).getByRole("button", { name: "Remove link depends on" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return new Response("garbled", { status: 200 });
      if (init?.method === "DELETE") return new Response(JSON.stringify({ error: { code: "x", message: "Not yours" } }), { status: 403 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["req.link"])));
      if (path.endsWith("/graph")) return new Response(JSON.stringify(GRAPH));
      if (path.endsWith("/watch")) return new Response(JSON.stringify({ watching: false, watchers: 0 }));
      return new Response(JSON.stringify(social({ links: [link("l1")] })));
    });
    await user.click(within(form).getByRole("button", { name: "Link" }));
    expect(await screen.findByText("Could not save the link")).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Remove link depends on" }));
    expect(await screen.findByText("Not yours")).toBeInTheDocument();
  });

  it("adds a link, then the form clears", async () => {
    const { user } = renderPanel(
      { "POST /api/v1/requirements/r1/links": link("l9", { target_id: "r2" }) },
      ["req.link"],
    );
    expect(await screen.findByText("No links yet.")).toBeInTheDocument();
    const form = await screen.findByRole("form", { name: "Add a link" });
    const target = within(form).getByRole("combobox", { name: "Other requirement" });
    await within(target).findByRole("option", { name: "R2" });
    await user.selectOptions(target, "r2");
    await user.click(within(form).getByRole("button", { name: "Link" }));
    await waitFor(() => expect(target).toHaveValue(""));
  });

  it("opens the thread, posts a comment and reports failed posts", async () => {
    const { user, calls, fetchMock } = renderPanel(
      {
        "GET /api/v1/requirements/r1/comments": [
          { id: "c1", author_id: null, author_name: null, body: "Old note", created_at: "2026-11-01T00:00:00Z", edited_at: null },
        ],
        "POST /api/v1/requirements/r1/comments": { id: "c2" },
      },
      ["req.comment"],
    );
    await user.click(await screen.findByRole("button", { name: "Comments (1)" }));
    const thread = await screen.findByRole("list", { name: "Comments" });
    expect(await within(thread).findByText("A former member")).toBeInTheDocument();

    const box = screen.getByRole("textbox", { name: "Add a comment" });
    fireEvent.change(box, { target: { value: "   " } });
    fireEvent.submit(box.closest("form") as HTMLFormElement);
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await user.type(box, "Agreed");
    await user.click(screen.getByRole("button", { name: "Comment" }));
    await waitFor(() => expect(box).toHaveValue(""));

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return new Response(JSON.stringify({ error: { code: "x", message: "Thread locked" } }), { status: 409 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["req.comment"])));
      if (path.endsWith("/comments")) return new Response("[]");
      if (path.endsWith("/graph")) return new Response(JSON.stringify(GRAPH));
      if (path.endsWith("/watch")) return new Response(JSON.stringify({ watching: false, watchers: 0 }));
      return new Response(JSON.stringify(social()));
    });
    await user.type(box, "Again");
    await user.click(screen.getByRole("button", { name: "Comment" }));
    expect(await screen.findByText("Thread locked")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return new Response("garbled", { status: 200 });
      const path = new URL(String(input)).pathname;
      if (path.endsWith("/permissions")) return new Response(JSON.stringify(myPermissions(["req.comment"])));
      if (path.endsWith("/comments")) return new Response("[]");
      return new Response(JSON.stringify(social()));
    });
    await user.click(screen.getByRole("button", { name: "Comment" }));
    expect(await screen.findByText("Could not post it")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hide comments" }));
    expect(screen.queryByRole("list", { name: "Comments" })).not.toBeInTheDocument();
  });
});

describe("WatchButton", () => {
  it("watches a requirement and refreshes its discussion", async () => {
    const { calls } = mockApi({
      "GET /api/v1/requirements/r1/watch": { watching: false, watchers: 0 },
      "PUT /api/v1/requirements/r1/watch": { watching: true, watchers: 1 },
    });
    const { user } = renderWithProviders(<WatchButton subject="requirements" id="r1" />);
    await user.click(await screen.findByRole("button", { name: "○ Watch" }));
    expect(await screen.findByRole("button", { name: /◉ Watching · 1/ })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(true);
  });

  it("watches with a count, and reports a refused or unreadable change", async () => {
    const { user, fetchMock } = (() => {
      const api = mockApi({
        "GET /api/v1/issues/i1/watch": { watching: true, watchers: 3 },
        "DELETE /api/v1/issues/i1/watch": [403, { error: { code: "x", message: "Cannot unwatch" } }],
      });
      return { ...api, ...renderWithProviders(<WatchButton subject="issues" id="i1" />) };
    })();
    const button = await screen.findByRole("button", { name: /◉ Watching · 3/ });
    await user.click(button);
    expect(await screen.findByText("Cannot unwatch")).toBeInTheDocument();
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method ? new Response("garbled", { status: 200 }) : new Response(JSON.stringify({ watching: true, watchers: 3 })),
    );
    await user.click(button);
    expect(await screen.findByText("Could not change it")).toBeInTheDocument();
  });
});
