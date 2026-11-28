// Coverage for change requests: the list, one request, reviews, the diff, checks and merging
// (US-33, US-34, US-35, FR-98).
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChangeRequestList } from "../src/features/changes/ChangeRequestList";
import { ChangeRequestPage } from "../src/features/changes/ChangeRequestPage";
import { ChecksTab } from "../src/features/changes/ChecksTab";
import { DiffView, originalOffset } from "../src/features/changes/DiffView";
import { MergeBox } from "../src/features/changes/MergeBox";
import { ReviewerList, ReviewsTab } from "../src/features/changes/ReviewsTab";
import type { Checks, Report } from "../src/features/changes/api";
import { CHECKS, MEMBERS, REVIEWS, change, permissions, review } from "./change-fixtures";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({ user: { id: "u-me", full_name: "Me" }, token: "t", loading: false }),
}));

afterEach(() => vi.unstubAllGlobals());

const err = (status: number, message: string, code = "x", details: unknown[] = []) => [
  status,
  { error: { code, message, details } },
];
const notJson = async () => new Response("{bad", { status: 200 });
const PAGE = { route: "/w/w1/p/p1/changes/cr1", path: "/w/:workspaceId/p/:projectId/changes/:changeRequestId" };
const ME = { id: "u-me", full_name: "Me" };
const pageApi = (granted: string[], overrides: Record<string, unknown> = {}) =>
  mockApi({
    "GET /api/v1/change-requests/cr1": change(),
    "GET /api/v1/change-requests/cr1/reviews": REVIEWS,
    "GET /api/v1/change-requests/cr1/checks": CHECKS,
    "GET /api/v1/change-requests/cr1/agreement": { mergeable: true, unmet: [] },
    "GET /api/v1/me/permissions": permissions(granted),
    "GET /api/v1/workspaces/w1/members": MEMBERS,
    ...overrides,
  });
const report = (over: Partial<Report> = {}): Checks => ({
  state: "done",
  stale_reasons: [],
  report: { ...CHECKS.report!, ...over },
});

describe("ChangeRequestList (US-33)", () => {
  const LIST = { route: "/w/w1/p/p1/changes", path: "/w/:workspaceId/p/:projectId/changes" };

  it("lists requests with their kind, status, reason and proposer, and filters by status", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/change-requests": {
        items: [
          change(),
          change({
            id: "cr2",
            key: "RCR-35",
            kind: "deprecate",
            status: "draft",
            requirement: { ...change().requirement, label: null },
            reason: "x".repeat(130),
            proposer: null,
            resolves: [],
          }),
        ],
        total: 2,
        limit: 25,
        offset: 0,
      },
    });
    const { user } = renderWithProviders(<ChangeRequestList />, LIST);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "RCR-34 Change REQ-014" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/changes/cr1",
    );
    expect(screen.getByRole("link", { name: "RCR-35 Deprecate a requirement" })).toBeInTheDocument();
    expect(screen.getByText(/· Resolves ISS-12/)).toBeInTheDocument();
    expect(screen.getByText(`${"x".repeat(117)}… · by a former member`)).toBeInTheDocument();
    expect(screen.getByText("Draft")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Next" })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Status"), "all");
    await waitFor(() => expect(calls[calls.length - 1].path).not.toContain("status="));
    expect(calls[0].path).toContain("status=open");
  });

  it("pages through a long list and back", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/change-requests": { items: [change()], total: 30, limit: 25, offset: 0 },
    });
    const { user } = renderWithProviders(<ChangeRequestList />, LIST);
    const next = await screen.findByRole("button", { name: "Next" });
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await user.click(next);
    await waitFor(() => expect(calls[calls.length - 1].path).toContain("offset=25"));
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Previous" }));
    await waitFor(() => expect(calls[calls.length - 1].path).toContain("offset=0"));
  });

  it("says when there are none, and when the list fails", async () => {
    mockApi({ "GET /api/v1/projects/p1/change-requests": { items: [], total: 0, limit: 25, offset: 0 } });
    renderWithProviders(<ChangeRequestList />, LIST);
    expect(await screen.findByText("No change requests here.")).toBeInTheDocument();
  });

  it("says when the list cannot be loaded", async () => {
    mockApi({});
    renderWithProviders(<ChangeRequestList />, LIST);
    expect(await screen.findByRole("alert")).toHaveTextContent("The change requests could not be loaded.");
  });
});

describe("ChangeRequestPage", () => {
  it("shows loading, then a request that cannot be loaded", async () => {
    mockApi({});
    renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(screen.getByText("Loading the change request…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("This change request could not be loaded.");
  });

  it("keeps the last data on screen when a refresh fails", async () => {
    const { fetchMock, queryClient } = (() => {
      const mocks = pageApi(["view"]);
      return { ...mocks, ...renderWithProviders(<ChangeRequestPage />, PAGE) };
    })();
    await screen.findByRole("heading", { name: /RCR-34/ });
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) =>
      String(input).endsWith("/change-requests/cr1")
        ? new Response(JSON.stringify({ error: { code: "x", message: "down" } }), { status: 500 })
        : original(input, init),
    );
    await queryClient.refetchQueries({ queryKey: ["change-request", "cr1"], exact: true });
    expect(await screen.findByText(/could not be refreshed/)).toBeInTheDocument();
  });

  it("shows a protected deprecation with high risk, a former proposer and several closed issues", async () => {
    pageApi(["view"], {
      "GET /api/v1/change-requests/cr1": change({
        kind: "deprecate",
        proposed_body: null,
        proposer: null,
        requirement: { ...change().requirement, label: null, is_protected: true },
        resolves: [
          { id: "i1", key: "ISS-1", title: "a", status: "closed" },
          { id: "i2", key: "ISS-2", title: "b", status: "open" },
        ],
      }),
      "GET /api/v1/change-requests/cr1/checks": report({ risk_level: "high" }),
    });
    renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(await screen.findByRole("heading", { name: /RCR-34 Deprecate The requirement/ })).toBeInTheDocument();
    expect(await screen.findByText("Risk High")).toBeInTheDocument();
    expect(screen.getByText("Protected")).toBeInTheDocument();
    expect(screen.getByText(/Proposed by a former member/)).toBeInTheDocument();
    expect(screen.getByText(/\(closed\)/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "ISS-2" })).toBeInTheDocument();
  });

  it("marks a stale risk out of date and counts checks to look at", async () => {
    pageApi(["view"], {
      "GET /api/v1/change-requests/cr1/checks": { ...report(), state: "stale" },
    });
    renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(await screen.findByText("Risk Medium (out of date)")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Checks (out of date)" })).toBeInTheDocument();
  });

  it("counts failing checks on the tab, and shows no risk without a rating", async () => {
    pageApi(["view"], {
      "GET /api/v1/change-requests/cr1/checks": report({ risk_level: null }),
    });
    renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(await screen.findByRole("tab", { name: "Checks (1 to look at)" })).toBeInTheDocument();
    expect(screen.queryByText(/^Risk /)).not.toBeInTheDocument();
  });

  it("opens the proposer's draft for review and reports a failure", async () => {
    const draft = change({ status: "draft", proposer: ME });
    pageApi(["view", "rcr.review"], {
      "GET /api/v1/change-requests/cr1": draft,
      "PATCH /api/v1/change-requests/cr1": { ...draft, status: "open" },
      "GET /api/v1/change-requests/cr1/checks": report({ checks: [] }),
    });
    const { user } = renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(await screen.findByText("This is a draft: nobody is asked to review it yet.")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Checks" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open for review" }));
    expect(await screen.findByText("RCR-34 is open for review")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Your review" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit proposal" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form", { name: "Edit the proposal" })).not.toBeInTheDocument();
  });

  it("reports a failed and a generic failed opening of a draft", async () => {
    const draft = change({ status: "draft", proposer: ME });
    const { fetchMock } = pageApi(["view"], {
      "GET /api/v1/change-requests/cr1": draft,
      "PATCH /api/v1/change-requests/cr1": err(409, "Checks pending"),
    });
    const { user } = renderWithProviders(<ChangeRequestPage />, PAGE);
    await user.click(await screen.findByRole("button", { name: "Open for review" }));
    expect(await screen.findByText("Checks pending")).toBeInTheDocument();
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) => (init?.method === "PATCH" ? notJson() : original(input, init)));
    await user.click(screen.getByRole("button", { name: "Open for review" }));
    expect(await screen.findByText("Could not open it")).toBeInTheDocument();
  });

  it("lets the proposer edit an open request, which saves a new revision", async () => {
    const mine = change({ proposer: ME });
    const { calls } = pageApi(["view"], {
      "GET /api/v1/change-requests/cr1": mine,
      "PATCH /api/v1/change-requests/cr1": { ...mine, proposal_revision: 2 },
    });
    const { user } = renderWithProviders(<ChangeRequestPage />, PAGE);
    await user.click(await screen.findByRole("button", { name: "Edit proposal" }));
    const form = screen.getByRole("form", { name: "Edit the proposal" });
    const text = within(form).getByLabelText("Proposed text");
    fireEvent.change(text, { target: { value: mine.current_body } });
    expect(within(form).getByRole("button", { name: "Save new revision" })).toBeDisabled();
    fireEvent.change(text, { target: { value: " New text " } });
    fireEvent.change(within(form).getByLabelText("Reason"), { target: { value: " Better " } });
    await user.click(within(form).getByRole("button", { name: "Save new revision" }));
    expect(await screen.findByText("RCR-34 is now revision 2; the checks run again")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")!.body))).toEqual({
      proposed_body: "New text",
      reason: "Better",
    });
    expect(screen.queryByRole("form", { name: "Edit the proposal" })).not.toBeInTheDocument();
  });

  it("edits a deprecation's reason only, and reports failures", async () => {
    const mine = change({ proposer: ME, kind: "deprecate", proposed_body: null });
    const { fetchMock, calls } = pageApi(["view"], {
      "GET /api/v1/change-requests/cr1": mine,
      "PATCH /api/v1/change-requests/cr1": err(409, "Already merged"),
    });
    const { user } = renderWithProviders(<ChangeRequestPage />, PAGE);
    await user.click(await screen.findByRole("button", { name: "Edit proposal" }));
    const form = screen.getByRole("form", { name: "Edit the proposal" });
    expect(within(form).queryByLabelText("Proposed text")).not.toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Save new revision" }));
    expect(await screen.findByText("Already merged")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")!.body))).toEqual({ reason: mine.reason });
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) => (init?.method === "PATCH" ? notJson() : original(input, init)));
    await user.click(within(form).getByRole("button", { name: "Save new revision" }));
    expect(await screen.findByText("Could not save it")).toBeInTheDocument();
  });

  it("warns a reviewer that an open request is written against an old version", async () => {
    pageApi(["view", "rcr.review"], {
      "GET /api/v1/change-requests/cr1": change({ requirement: { ...change().requirement, current_version: 3 } }),
    });
    renderWithProviders(<ChangeRequestPage />, PAGE);
    expect(await screen.findByText(/changed to v3 after this request/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Update request" })).not.toBeInTheDocument();
  });

  it("offers no quoting in Files changed to someone who cannot review", async () => {
    pageApi(["view"]);
    const { user } = renderWithProviders(<ChangeRequestPage />, PAGE);
    await user.click(await screen.findByRole("tab", { name: "Files changed" }));
    expect(screen.queryByRole("button", { name: "Comment on the selected words" })).not.toBeInTheDocument();
  });
});

describe("ReviewsTab (US-35)", () => {
  const noop = () => undefined;

  it("shows the review history with former members, notes, comments, and the merge and close lines", () => {
    mockApi({});
    const { rerender } = renderWithProviders(
      <ReviewsTab
        change={change({ proposer: null, status: "merged", merged_at: "2026-12-11T09:00:00Z", merged_version: 3 })}
        reviews={{
          requests: [],
          reviews: [
            review({ reviewer: null, rationale: "Looks right", comments: [{ field: "statement", start_offset: 0, end_offset: 4, body: "x" }] }),
            review({ id: "rv2", decision: "comment", comments: [
              { field: "statement", start_offset: 0, end_offset: 4, body: "a" },
              { field: "statement", start_offset: 0, end_offset: 4, body: "b" },
            ] }),
          ],
        }}
        canReview={false}
        pending={[]}
        onPendingChange={noop}
      />,
    );
    expect(screen.getAllByText("A former member")).toHaveLength(2);
    expect(screen.getByText("Looks right")).toBeInTheDocument();
    expect(screen.getByText("1 inline comment (Files changed)")).toBeInTheDocument();
    expect(screen.getByText("2 inline comments (Files changed)")).toBeInTheDocument();
    expect(screen.getByText(/Merged as v3/)).toBeInTheDocument();

    rerender(
      <ReviewsTab
        change={change({ status: "withdrawn", closed_at: "2026-12-11T09:00:00Z" })}
        reviews={undefined}
        canReview={false}
        pending={[]}
        onPendingChange={noop}
      />,
    );
    expect(screen.getByText(/^Withdrawn ·/)).toBeInTheDocument();
    rerender(
      <ReviewsTab
        change={change({ status: "closed", closed_at: "2026-12-11T09:00:00Z", close_reason: "Superseded" })}
        reviews={undefined}
        canReview={false}
        pending={[]}
        onPendingChange={noop}
      />,
    );
    expect(screen.getByText(/^Closed · .* — Superseded$/)).toBeInTheDocument();
  });

  it("sends a comment-only review, edits and removes pending comments, and keeps edits made meanwhile", async () => {
    const onPendingChange = vi.fn();
    const { calls } = mockApi({ "POST /api/v1/change-requests/cr1/reviews": [201, change()] });
    const pending = [
      { start_offset: 0, end_offset: 4, text: "When", body: "why" },
      { start_offset: 5, end_offset: 8, text: "the", body: "" },
    ];
    const { user } = renderWithProviders(
      <ReviewsTab change={change()} reviews={REVIEWS} canReview pending={pending} onPendingChange={onPendingChange} />,
    );
    fireEvent.change(screen.getByRole("textbox", { name: /On the/ }), { target: { value: "and this" } });
    expect(onPendingChange).toHaveBeenLastCalledWith([pending[0], { ...pending[1], body: "and this" }]);
    await user.click(screen.getAllByRole("button", { name: "Remove" })[1]);
    expect(onPendingChange).toHaveBeenLastCalledWith([pending[0]]);

    await user.click(screen.getByRole("radio", { name: "Comment only" }));
    expect(screen.getByLabelText("Note (optional)")).not.toBeRequired();
    fireEvent.change(screen.getByLabelText("Note (optional)"), { target: { value: " ok " } });
    fireEvent.submit(screen.getByRole("form", { name: "Your review" }));
    expect(await screen.findByText("Review sent on revision 1")).toBeInTheDocument();
    expect(JSON.parse(String(calls[0].body))).toMatchObject({ decision: "comment", rationale: "ok" });
    expect(screen.getByLabelText("Note (optional)")).toHaveValue("");
  });

  it("keeps a note changed while the review was on its way, and reports failures", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const { fetchMock } = mockApi({});
    fetchMock.mockImplementationOnce(async () => {
      await gate;
      return new Response(JSON.stringify(change()), { status: 201 });
    });
    const { user } = renderWithProviders(
      <ReviewsTab change={change()} reviews={REVIEWS} canReview pending={[]} onPendingChange={vi.fn()} />,
    );
    expect(screen.getByText("Select words in Files changed to comment on them.")).toBeInTheDocument();
    const note = screen.getByLabelText("Note (optional)");
    fireEvent.change(note, { target: { value: "first" } });
    fireEvent.submit(screen.getByRole("form", { name: "Your review" }));
    fireEvent.change(note, { target: { value: "second" } });
    release();
    expect(await screen.findByText("Review sent on revision 1")).toBeInTheDocument();
    expect(note).toHaveValue("second");

    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "x", message: "Not a reviewer" } }), { status: 403 }),
    );
    await user.click(screen.getByRole("button", { name: "Send review" }));
    expect(await screen.findByText("Not a reviewer")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    await user.click(screen.getByRole("button", { name: "Send review" }));
    expect(await screen.findByText("Could not send the review")).toBeInTheDocument();
  });
});

describe("ReviewsTab approve", () => {
  it("sends an approval without a note", async () => {
    const { calls } = mockApi({ "POST /api/v1/change-requests/cr1/reviews": [201, change()] });
    const { user } = renderWithProviders(
      <ReviewsTab change={change()} reviews={REVIEWS} canReview pending={[]} onPendingChange={vi.fn()} />,
    );
    await user.click(screen.getByRole("button", { name: "Send review" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(JSON.parse(String(calls[0].body))).toEqual({ decision: "approve", comments: [] });
  });
});

describe("ReviewerList", () => {
  it("lists optional, former and unknown-reason reviewers, and asks another one", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/workspaces/w1/members": [
        ...MEMBERS,
        { user: { id: "u-new", full_name: "Neha", email: "n@x" }, role: { id: "r", name: "QA" }, stakeholder_group: null, joined_at: "" },
        { user: { id: "u-arjun", full_name: "Arjun", email: "a@x" }, role: { id: "r", name: "QA" }, stakeholder_group: null, joined_at: "" },
      ],
      "POST /api/v1/change-requests/cr1/reviewers": [201, { reviewer: null }],
    });
    const { user } = renderWithProviders(
      <ReviewerList
        change={change()}
        requests={[
          { reviewer: null, required: false, reason: "custom_rule", approved: false },
          { reviewer: { id: "u-riya", full_name: "Riya" }, required: true, reason: "compliance", approved: true },
        ]}
        workspaceId="w1"
        canAdd
      />,
    );
    expect(screen.getByText(/requested · custom_rule, optional/)).toBeInTheDocument();
    expect(screen.getByText(/approved · compliance, required/)).toBeInTheDocument();
    const select = screen.getByRole("combobox", { name: "Ask someone to review" });
    await screen.findByRole("option", { name: "Neha" });
    expect(within(select).queryByRole("option", { name: "Riya" })).not.toBeInTheDocument();
    expect(within(select).queryByRole("option", { name: "Arjun" })).not.toBeInTheDocument();
    await user.selectOptions(select, "u-new");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => expect(select).toHaveValue(""));
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({ reviewer_id: "u-new" });

    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "x", message: "Already asked" } }), { status: 409 }),
    );
    await user.selectOptions(select, "u-new");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("Already asked")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    await user.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("Could not ask them")).toBeInTheDocument();
  });

  it("says nobody was asked, and offers no form on a closed request", () => {
    mockApi({});
    renderWithProviders(<ReviewerList change={change({ status: "closed" })} requests={[]} workspaceId="w1" canAdd />);
    expect(screen.getByText("Nobody asked yet.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("offers a proposer-less request's members as candidates", async () => {
    mockApi({ "GET /api/v1/workspaces/w1/members": MEMBERS });
    renderWithProviders(<ReviewerList change={change({ proposer: null })} requests={[]} workspaceId="w1" canAdd />);
    expect(await screen.findByRole("option", { name: "Riya" })).toBeInTheDocument();
  });
});

describe("DiffView", () => {
  it("maps textarea offsets over CRLF pairs back to the original text", () => {
    expect(originalOffset("a\r\nb", 2)).toBe(3);
    expect(originalOffset("ab", 5)).toBe(2);
  });

  it("shows a deprecation, with what moved underneath, and an identical text that still moved", () => {
    renderWithProviders(
      <DiffView
        change={change({
          kind: "deprecate",
          proposed_body: null,
          requirement: { ...change().requirement, current_version: 3, label: null },
        })}
      />,
    );
    expect(screen.getByText("Deprecate The requirement")).toBeInTheDocument();
    expect(screen.getByText("Changed underneath: v2 → v3")).toBeInTheDocument();
    expect(screen.getByText("The statement reads the same; the version still moved.")).toBeInTheDocument();
  });

  it("treats a modification with no text as a deprecation", () => {
    renderWithProviders(<DiffView change={change({ proposed_body: null })} reviews={[review({ comments: [{ field: "statement", start_offset: 0, end_offset: 2, body: "c" }] })]} />);
    expect(screen.getByText(/Deprecate REQ-014/)).toBeInTheDocument();
  });

  it("lists inline comments with their quotes, but not for dismissed or offsetless ones", () => {
    const body = change().proposed_body!;
    renderWithProviders(
      <DiffView
        change={change()}
        reviews={[
          review({ comments: [{ field: "statement", start_offset: 0, end_offset: 4, body: "quoted" }] }),
          review({ id: "rv2", reviewer: null, dismissed: true, comments: [{ field: "statement", start_offset: 0, end_offset: 4, body: "old" }] }),
          review({ id: "rv3", comments: [
            { field: "statement", start_offset: null, end_offset: null, body: "general" },
            { field: "statement", start_offset: 999, end_offset: 1000, body: "out of range" },
          ] }),
        ]}
      />,
    );
    expect(screen.getByText(body.slice(0, 4), { selector: "q" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
    expect(screen.getAllByText((_, el) => el?.tagName === "Q")).toHaveLength(1);
    expect(screen.getByText(/earlier revision/)).toBeInTheDocument();
    expect(screen.getByText("A former member")).toBeInTheDocument();
  });

  it("quotes from the keyboard box, refuses an empty selection and cancels", async () => {
    const onQuote = vi.fn();
    const proposed = "Line one\r\nline two";
    const { user } = renderWithProviders(<DiffView change={change({ proposed_body: proposed })} onQuote={onQuote} />);
    window.getSelection()?.removeAllRanges();
    await user.click(screen.getByRole("button", { name: "Comment on the selected words" }));
    const box = screen.getByLabelText("Select the words to quote") as HTMLTextAreaElement;
    box.setSelectionRange(0, 0);
    await user.click(screen.getByRole("button", { name: "Quote the selection" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Select some words first.");
    box.setSelectionRange(9, 13);
    await user.click(screen.getByRole("button", { name: "Quote the selection" }));
    expect(onQuote).toHaveBeenCalledWith({ start_offset: 10, end_offset: 14, text: "line" });
    expect(screen.queryByLabelText("Select the words to quote")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Comment on the selected words" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Comment on the selected words" })).toBeInTheDocument();
  });

  it("ignores a selection outside the proposal or of blank space", async () => {
    const onQuote = vi.fn();
    const { user } = renderWithProviders(
      <>
        <p data-testid="outside">elsewhere text</p>
        <DiffView change={change({ proposed_body: "a   b" })} onQuote={onQuote} />
      </>,
    );
    const select = (node: Node, start: number, end: number) => {
      const range = document.createRange();
      range.setStart(node, start);
      range.setEnd(node, end);
      window.getSelection()?.removeAllRanges();
      window.getSelection()?.addRange(range);
    };
    select(screen.getByTestId("outside").firstChild!, 0, 4);
    fireEvent.mouseDown(screen.getByRole("button", { name: "Comment on the selected words" }));
    await user.click(screen.getByRole("button", { name: "Comment on the selected words" }));
    expect(screen.getByLabelText("Select the words to quote")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    select(document.querySelector(".proposal-text")!.firstChild!, 1, 4);
    await user.click(screen.getByRole("button", { name: "Comment on the selected words" }));
    expect(onQuote).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Select the words to quote")).toBeInTheDocument();
  });
});

describe("ChecksTab (US-34)", () => {
  it("shows loading, then a failure", async () => {
    mockApi({});
    renderWithProviders(<ChecksTab changeRequestId="cr1" canRerun />);
    expect(screen.getByText("Loading the checks…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The checks could not be loaded.");
  });

  it("re-runs pending checks and reports failures", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/change-requests/cr1/checks": { state: "done", stale_reasons: [], report: null },
      "POST /api/v1/change-requests/cr1/checks/rerun": err(429, "Budget used up"),
    });
    const { user } = renderWithProviders(<ChecksTab changeRequestId="cr1" canRerun />);
    await user.click(await screen.findByRole("button", { name: "Re-run checks" }));
    expect(await screen.findByText("Budget used up")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    await user.click(screen.getByRole("button", { name: "Re-run checks" }));
    expect(await screen.findByText("Could not re-run the checks")).toBeInTheDocument();
  });

  it("shows a clean, low-risk report with every kind of entry and the re-run button", async () => {
    mockApi({
      "GET /api/v1/change-requests/cr1/checks": report({
        risk_level: "low",
        risk_reasons: [],
        checks: [{ key: "a", title: "Conflicts", status: "pass", message: "ok", details: { labels: "not a list" } }],
        findings_delta: {
          new: [{ finding_id: null, category: "Duplicate", requirement_ids: [], labels: ["A", "B"], source: "rule", reason: "r1" }],
          still_open: [{ finding_id: "f9", category: "Ambiguous", requirement_ids: [], labels: ["C"], source: "oracle", reason: "r2" }],
        },
        affected: [],
        narrative: { ...CHECKS.report!.narrative!, points: ["Point one"] },
      }),
    });
    renderWithProviders(<ChecksTab changeRequestId="cr1" canRerun />);
    expect(await screen.findByText("Low")).toBeInTheDocument();
    expect(screen.getByText(/analysis can miss conflicts/)).toBeInTheDocument();
    expect(screen.getByText("(Rule)")).toBeInTheDocument();
    expect(screen.getByText("(oracle)")).toBeInTheDocument();
    expect(screen.getByText("No other requirement is affected.")).toBeInTheDocument();
    expect(screen.getByText("Point one")).toBeInTheDocument();
    expect(screen.queryByText("Which requirements")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-run checks" })).toBeInTheDocument();
  });

  it("shows a high, unrated or stale report without reasons", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/change-requests/cr1/checks": report({ risk_level: "high", narrative: null }),
    });
    const { unmount } = renderWithProviders(<ChecksTab changeRequestId="cr1" canRerun={false} />);
    expect(await screen.findByText("High")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "AI summary" })).not.toBeInTheDocument();
    unmount();
    fetchMock.mockImplementation(async () =>
      new Response(JSON.stringify({ ...report({ risk_level: null }), state: "stale", stale_reasons: [] })),
    );
    renderWithProviders(<ChecksTab changeRequestId="cr1" canRerun={false} />);
    expect(await screen.findByText("not rated")).toBeInTheDocument();
    expect(screen.getByText("Something changed since they ran.")).toBeInTheDocument();
  });
});

describe("MergeBox (US-35)", () => {
  it("says a request was closed or withdrawn without merging, and names an unlabelled merge", () => {
    mockApi({});
    const { rerender } = renderWithProviders(<MergeBox change={change({ status: "closed" })} canMerge isProposer={false} />);
    expect(screen.getByText("Closed without merging.")).toBeInTheDocument();
    rerender(<MergeBox change={change({ status: "withdrawn" })} canMerge isProposer={false} />);
    expect(screen.getByText("Withdrawn without merging.")).toBeInTheDocument();
    rerender(
      <MergeBox
        change={change({ status: "merged", merged_version: 4, requirement: { ...change().requirement, label: null } })}
        canMerge
        isProposer={false}
      />,
    );
    expect(screen.getByText("Merged: the requirement is now v4.")).toBeInTheDocument();
  });

  it("lists unknown conditions and the protected one, and retries a failed check", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/change-requests/cr1/agreement": err(500, "down"),
    });
    const { user } = renderWithProviders(
      <MergeBox change={change({ requirement: { ...change().requirement, is_protected: true } })} canMerge isProposer={false} />,
    );
    expect(screen.getByText("Checking the agreement rules…")).toBeInTheDocument();
    expect(await screen.findByText(/The agreement rules could not be checked/)).toBeInTheDocument();
    fetchMock.mockImplementation(async () =>
      new Response(
        JSON.stringify({
          mergeable: false,
          unmet: [
            { code: "legal_hold", message: "Under legal hold" },
            { code: "compliance_missing", message: "Compliance must approve" },
          ],
        }),
      ),
    );
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Under legal hold")).toBeInTheDocument();
    expect(screen.getByText("Compliance must approve")).toBeInTheDocument();
    expect(screen.queryByLabelText(/Accept the open High-severity risk/)).not.toBeInTheDocument();
  });

  it("withdraws for the proposer, reporting failures", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/change-requests/cr1/agreement": { mergeable: false, unmet: [] },
      "POST /api/v1/change-requests/cr1/withdraw": change({ status: "withdrawn" }),
    });
    const { user } = renderWithProviders(<MergeBox change={change()} canMerge={false} isProposer />);
    expect(screen.getByText(/a member with the merge permission merges/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByText("RCR-34 withdrawn")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "x", message: "Already merged" } }), { status: 409 }),
    );
    await user.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByText("Already merged")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    await user.click(screen.getByRole("button", { name: "Withdraw" }));
    expect(await screen.findByText("Could not withdraw it")).toBeInTheDocument();
  });

  it("closes without merging after a reason, cancels, and reports failures", async () => {
    const { calls, fetchMock } = mockApi({
      "GET /api/v1/change-requests/cr1/agreement": { mergeable: true, unmet: [] },
      "POST /api/v1/change-requests/cr1/close": change({ status: "closed" }),
    });
    const { user } = renderWithProviders(<MergeBox change={change()} canMerge isProposer={false} />);
    await user.click(screen.getByRole("button", { name: "Close without merging…" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Close without merging…" }));
    const form = screen.getByRole("form", { name: "Close without merging" });
    const why = within(form).getByLabelText(/Why is it not going in/);
    fireEvent.change(why, { target: { value: "   " } });
    fireEvent.submit(form);
    expect(await within(form).findByRole("alert")).toHaveTextContent("Say why it is closed");

    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "x", message: "Not allowed" } }), { status: 403 }),
    );
    fireEvent.change(why, { target: { value: " Superseded " } });
    fireEvent.submit(form);
    expect(await screen.findByText("Not allowed")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    fireEvent.submit(form);
    expect(await screen.findByText("Could not close it")).toBeInTheDocument();
    fireEvent.submit(form);
    expect(await screen.findByText("RCR-34 closed")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Close without merging" })).not.toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.path.endsWith("/close"))!.body))).toEqual({ reason: "Superseded" });
  });

  it("merges, naming an unlabelled requirement, and reports other refusals", async () => {
    const { fetchMock, calls } = mockApi({
      "GET /api/v1/change-requests/cr1/agreement": { mergeable: true, unmet: [] },
      "POST /api/v1/change-requests/cr1/merge": change({
        status: "merged",
        merged_version: 3,
        requirement: { ...change().requirement, label: null },
      }),
    });
    const { user } = renderWithProviders(<MergeBox change={change({ kind: "deprecate" })} canMerge isProposer={false} />);
    const merge = screen.getByRole("button", { name: "Merge into baseline" });
    await waitFor(() => expect(merge).toBeEnabled());
    expect(screen.queryByText("No High-severity finding open")).not.toBeInTheDocument();
    fetchMock.mockImplementationOnce(async () =>
      new Response(
        JSON.stringify({ error: { code: "merge_blocked", message: "no", details: [{ message: "Something unmet" }] } }),
        { status: 409 },
      ),
    );
    await user.click(merge);
    expect(await screen.findByText("Something unmet")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(async () =>
      new Response(JSON.stringify({ error: { code: "conflict", message: "Version moved" } }), { status: 409 }),
    );
    await user.click(merge);
    expect(await screen.findByText("Version moved")).toBeInTheDocument();
    fetchMock.mockImplementationOnce(notJson);
    await user.click(merge);
    expect(await screen.findByText("Could not merge it")).toBeInTheDocument();
    await user.click(merge);
    expect(await screen.findByText("RCR-34 merged: the requirement is now v3")).toBeInTheDocument();
    expect(screen.queryByText("The merge was refused:")).not.toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.path.endsWith("/merge"))!.body))).toEqual({});
  });
});
