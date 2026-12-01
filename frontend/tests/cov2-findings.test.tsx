// Coverage for findings (US-05, US-07, US-08, US-09, US-10, US-45): the list's filters and pages,
// the side-by-side drawer, severity overrides, review actions and the suggestion panel.
import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, type RenderResult } from "@testing-library/react";
import type { Finding } from "../src/features/findings/api";
import { FindingCard } from "../src/features/findings/FindingCard";
import { FindingDrawer } from "../src/features/findings/FindingDrawer";
import { FindingsPage } from "../src/features/findings/FindingsPage";
import { SeverityControl } from "../src/features/findings/SeverityControl";
import { SuggestionPanel } from "../src/features/findings/SuggestionPanel";
import type { Suggestion } from "../src/features/findings/suggestions";
import { ReviewActions } from "../src/features/review/ReviewActions";
import { finding, myPermissions, page } from "./cov2-fixtures";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

const PATH = "/w/:workspaceId/p/:projectId/findings";
const ROUTE = "/w/w1/p/p1/findings";
const single = (overrides: Partial<Finding> = {}): Finding =>
  finding({ category: "Ambiguous", requirements: [finding().requirements[0]], ...overrides });

describe("FindingsPage", () => {
  it("filters by category and review state, pages through and opens a finding", async () => {
    const { calls } = mockApi({
      "GET /api/v1/projects/p1/findings": { ...page([finding()]), total: 45 },
      "GET /api/v1/findings/f1": finding(),
      "GET /api/v1/me/permissions": myPermissions([]),
    });
    const { user } = renderWithProviders(<FindingsPage />, { route: `${ROUTE}?status=confirmed`, path: PATH });
    expect(screen.getByText("Loading findings…")).toBeInTheDocument();
    const pages = await screen.findByRole("navigation", { name: "Pages" });
    expect(within(pages).getByText("1–20 of 45")).toBeInTheDocument();
    await user.click(within(pages).getByRole("button", { name: "Next" }));
    expect(await within(pages).findByText("21–40 of 45")).toBeInTheDocument();
    await user.click(within(pages).getByRole("button", { name: "Next" }));
    expect(await within(pages).findByText("41–45 of 45")).toBeInTheDocument();
    expect(within(pages).getByRole("button", { name: "Next" })).toBeDisabled();
    await user.click(within(pages).getByRole("button", { name: "Previous" }));
    expect(await within(pages).findByText("21–40 of 45")).toBeInTheDocument();

    const filters = screen.getByRole("group", { name: "Filter findings" });
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Category/ }), "Duplicate");
    await waitFor(() => expect(calls.some((c) => c.path.includes("category=Duplicate") && c.path.includes("offset=0"))).toBe(true));
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Category/ }), "");
    await user.selectOptions(within(filters).getByRole("combobox", { name: /Review/ }), "");
    await waitFor(() => expect(calls[calls.length - 1].path).not.toContain("status="));

    await user.click(screen.getByRole("button", { name: "View side by side" }));
    const drawer = await screen.findByRole("dialog", { name: "Conflicting finding" });
    await user.click(within(drawer).getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("says when the findings could not be loaded", async () => {
    mockApi({ "GET /api/v1/projects/p1/findings": [500, { error: { code: "boom", message: "x" } }] });
    renderWithProviders(<FindingsPage />, { route: ROUTE, path: PATH });
    expect(await screen.findByRole("alert")).toHaveTextContent("The findings could not be loaded.");
  });
});

describe("FindingCard", () => {
  it("names unnumbered requirements and shows a decided state", () => {
    renderWithProviders(
      <FindingCard finding={single({ status: "dismissed", requirements: [{ ...finding().requirements[0], label: null }] })} />,
    );
    expect(screen.getByRole("article", { name: "Ambiguous finding about unnumbered requirement" })).toBeInTheDocument();
    expect(screen.getByText("Dismissed")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "View side by side" })).not.toBeInTheDocument();
  });
});

describe("FindingDrawer", () => {
  function renderDrawer(data: Finding | [number, unknown], granted: string[] = [], extra: Record<string, unknown> = {}) {
    const api = mockApi({
      "GET /api/v1/findings/f1": data,
      "GET /api/v1/me/permissions": myPermissions(granted),
      "GET /api/v1/projects/p1/findings": page([]),
      ...extra,
    });
    const view = renderWithProviders(<FindingDrawer projectId="p1" findingId="f1" onClose={() => undefined} />, {
      route: ROUTE,
      path: PATH,
    });
    return { ...api, ...view };
  }

  it("says when the finding could not be loaded", async () => {
    renderDrawer([500, { error: { code: "boom", message: "x" } }]);
    expect(screen.getByRole("dialog", { name: "Finding" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("This finding could not be loaded.");
  });

  it("shows a single unnumbered requirement with what is vague and missing", async () => {
    renderDrawer(
      single({
        low_confidence: true,
        vague_terms: ["promptly", "fast"],
        missing_information: ["the timeout value"],
        context_version: null,
        prompt_version: null,
        requirements: [{ ...finding().requirements[0], label: null, is_protected: true }],
      }),
    );
    const drawer = await screen.findByRole("dialog", { name: "Ambiguous finding" });
    const notes = await within(drawer).findAllByRole("note");
    expect(notes.some((note) => /Low confidence/.test(note.textContent ?? ""))).toBe(true);
    const side = within(drawer).getByRole("region", { name: "Requirement" });
    expect(within(side).getByText(/Unnumbered/)).toBeInTheDocument();
    expect(within(side).getByText("Protected")).toBeInTheDocument();
    expect(within(drawer).getByText("“promptly”, “fast”")).toBeInTheDocument();
    expect(within(drawer).getByText("the timeout value")).toBeInTheDocument();
    expect(within(drawer).getByText(/Produced by AI analysis\. People decide/)).toBeInTheDocument();
  });

  it("records an answer to the clarification question and reports a failure", async () => {
    const withQuestion = finding({
      clarification: {
        id: "c1",
        finding_id: "f1",
        question: "Which timeout wins?",
        addressed_to: null,
        answered: false,
        resolution: null,
        resolved_by: null,
        resolved_at: null,
      },
    });
    const { user, fetchMock } = renderDrawer(withQuestion, ["req.comment"], {
      "POST /api/v1/clarifications/c1/answer": [409, { error: { code: "answered", message: "Already answered" } }],
    });
    const panel = await screen.findByRole("region", { name: "Clarification" });
    await user.type(await within(panel).findByRole("textbox", { name: "Answer" }), "15 minutes");
    await user.click(within(panel).getByRole("button", { name: "Record answer" }));
    expect(await screen.findByText("Already answered")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Response("garbled", { status: 200 }) : new Response(JSON.stringify(withQuestion)),
    );
    await user.click(within(panel).getByRole("button", { name: "Record answer" }));
    expect(await screen.findByText("Could not save the answer")).toBeInTheDocument();
  });
});

describe("SeverityControl", () => {
  function renderSeverity(f: Finding, granted: string[], extra: Record<string, unknown> = {}) {
    const api = mockApi({ "GET /api/v1/me/permissions": myPermissions(granted), ...extra });
    return { ...api, ...renderWithProviders(<SeverityControl projectId="p1" finding={f} />) };
  }

  it("starts an unset severity at Medium, needs a reason and can be cancelled", async () => {
    const { user, calls } = renderSeverity(finding({ severity: null }), ["finding.review"]);
    await user.click(await screen.findByRole("button", { name: "Change severity…" }));
    const form = screen.getByRole("form", { name: "Change severity" });
    expect(within(form).getByRole("radio", { name: "Medium" })).toBeChecked();
    fireEvent.submit(form);
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await user.click(within(form).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
  });

  it("reports a refused or unreadable change", async () => {
    const { user, fetchMock } = renderSeverity(finding(), ["finding.review"], {
      "PATCH /api/v1/findings/f1/severity": [403, { error: { code: "forbidden", message: "Not yours to change" } }],
    });
    await user.click(await screen.findByRole("button", { name: "Change severity…" }));
    await user.click(screen.getByRole("radio", { name: "Low" }));
    await user.type(screen.getByRole("textbox", { name: /Reason/ }), "Edge case");
    await user.click(screen.getByRole("button", { name: "Save severity" }));
    expect(await screen.findByText("Not yours to change")).toBeInTheDocument();

    fetchMock.mockImplementation(async () => new Response("garbled", { status: 200 }));
    await user.click(screen.getByRole("button", { name: "Save severity" }));
    expect(await screen.findByText("Could not change the severity")).toBeInTheDocument();
  });
});

describe("ReviewActions", () => {
  function renderActions(f: Finding, extra: Record<string, unknown> = {}) {
    const api = mockApi({
      "GET /api/v1/me/permissions": myPermissions(["finding.review"]),
      "GET /api/v1/projects/p1/findings": page([
        f,
        finding({ id: "f2", requirements: [{ ...finding().requirements[0], label: null }, finding().requirements[1]] }),
        finding({ id: "f3", status: "dismissed" }),
      ]),
      ...extra,
    });
    return { ...api, ...renderWithProviders(<ReviewActions finding={f} projectId="p1" />) };
  }
  const review = () => screen.getByRole("region", { name: "Review" });

  it("merges into another live finding, with and without a note", async () => {
    const { user, calls } = renderActions(finding({ resolved: true }), {
      "POST /api/v1/findings/f1/review": finding({ status: "merged" }),
    });
    expect(within(review()).getByText("Resolved")).toBeInTheDocument();
    await user.click(await within(review()).findByRole("button", { name: "Merge…" }));
    const form = within(review()).getByRole("button", { name: "Merge" }).closest("form") as HTMLFormElement;
    fireEvent.submit(form);
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    const into = within(review()).getByRole("combobox", { name: "Merge into" });
    expect(within(into).getAllByRole("option")).toHaveLength(2);
    expect(within(into).getByRole("option", { name: "— ↔ REQ-002 · 86%" })).toBeInTheDocument();
    await user.selectOptions(into, "f2");
    await user.click(within(review()).getByRole("button", { name: "Merge" }));
    expect(await screen.findByText("Finding merged")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ action: "merge", merge_into: "f2" });

    await user.click(within(review()).getByRole("button", { name: "Merge…" }));
    await user.selectOptions(within(review()).getByRole("combobox", { name: "Merge into" }), "f2");
    await user.type(within(review()).getByRole("textbox", { name: "Note (optional)" }), "same pair");
    await user.click(within(review()).getByRole("button", { name: "Merge" }));
    await waitFor(() =>
      expect(JSON.parse(String(calls.filter((c) => c.method === "POST")[1]?.body))).toEqual({
        action: "merge",
        merge_into: "f2",
        reason: "same pair",
      }),
    );
  });

  it("reclassifies a single-requirement finding with a note and reports failures", async () => {
    const { user, calls, fetchMock } = renderActions(single(), {
      "POST /api/v1/findings/f1/review": [409, { error: { code: "stale", message: "Already reviewed" } }],
    });
    await user.click(await within(review()).findByRole("button", { name: "Reclassify…" }));
    const select = within(review()).getByRole("combobox", { name: "New category" });
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["Choose…", "Incomplete"]);
    fireEvent.submit(select.closest("form") as HTMLFormElement);
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await user.selectOptions(select, "Incomplete");
    await user.type(within(review()).getByRole("textbox", { name: "Note (optional)" }), "missing a value");
    await user.click(within(review()).getByRole("button", { name: "Reclassify" }));
    expect(await screen.findByText("Already reviewed")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      action: "reclassify",
      category: "Incomplete",
      reason: "missing a value",
    });

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "POST" ? new Response("garbled", { status: 200 }) : new Response(JSON.stringify(page([]))),
    );
    await user.click(within(review()).getByRole("button", { name: "Reclassify" }));
    expect(await screen.findByText("Review failed")).toBeInTheDocument();
  });

  it("reopens a decided finding", async () => {
    const { user, calls } = renderActions(finding({ status: "dismissed" }), {
      "POST /api/v1/findings/f1/review": finding(),
    });
    expect(within(review()).queryByRole("button", { name: "Dismiss…" })).not.toBeInTheDocument();
    await user.click(await within(review()).findByRole("button", { name: "Reopen" }));
    expect(await screen.findByText("Finding reopened")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({ action: "reopen" });
  });

  it("offers no merge target while the other findings cannot be read", async () => {
    mockApi({
      "GET /api/v1/me/permissions": myPermissions(["finding.review"]),
      "GET /api/v1/projects/p1/findings": [500, { error: { code: "boom", message: "x" } }],
    });
    const { user } = renderWithProviders(<ReviewActions finding={finding()} projectId="p1" />);
    await user.click(await within(review()).findByRole("button", { name: "Merge…" }));
    const into = within(review()).getByRole("combobox", { name: "Merge into" });
    expect(within(into).getAllByRole("option")).toHaveLength(1);
  });

  it("reclassifies without a note", async () => {
    const { user, calls } = renderActions(finding(), {
      "POST /api/v1/findings/f1/review": finding({ status: "reclassified" }),
    });
    await user.click(await within(review()).findByRole("button", { name: "Reclassify…" }));
    await user.selectOptions(within(review()).getByRole("combobox", { name: "New category" }), "Duplicate");
    await user.click(within(review()).getByRole("button", { name: "Reclassify" }));
    expect(await screen.findByText("Finding reclassified")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toEqual({
      action: "reclassify",
      category: "Duplicate",
    });
  });
});

describe("SuggestionPanel", () => {
  const suggestion = (overrides: Partial<Suggestion> = {}): Suggestion => ({
    id: "s1",
    finding_id: "f1",
    category: "Conflicting",
    status: "ready",
    label: "AI",
    options: [
      {
        text: "Sessions time out after [TBD — confirm] minutes.",
        target: "REQ-001",
        target_requirement_id: "r1",
        trade_off: "Shorter sessions",
        confidence: 0.8,
        tbd_slots: ["the timeout"],
      },
      {
        text: "Record that REQ-002 overrides REQ-001.",
        target: null,
        target_requirement_id: null,
        trade_off: "No text change",
        confidence: 0.6,
        tbd_slots: [],
      },
    ],
    instruction: null,
    error: null,
    preferences: [],
    my_outcome: null,
    ...overrides,
  });

  function renderPanel(data: Suggestion | [number, unknown], granted: string[], extra: Record<string, unknown> = {}) {
    const api = mockApi({
      "GET /api/v1/findings/f1/suggestions": data,
      "GET /api/v1/findings/f1": finding(),
      "GET /api/v1/me/permissions": myPermissions(granted),
      ...extra,
    });
    const view: RenderResult & { user: ReturnType<typeof renderWithProviders>["user"] } = renderWithProviders(
      <SuggestionPanel findingId="f1" />,
      { route: ROUTE, path: PATH },
    );
    return { ...api, ...view };
  }

  it("shows nothing when the suggestions cannot be read", async () => {
    renderPanel([500, { error: { code: "boom", message: "x" } }], []);
    expect(screen.getByText("Loading suggestions…")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Loading suggestions…")).not.toBeInTheDocument());
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });

  it("waits for the budget and explains a failed generation", async () => {
    const first = renderPanel(suggestion({ status: "waiting_budget" }), []);
    expect(await screen.findByText("Waiting for this month's AI budget.")).toBeInTheDocument();
    first.unmount();
    renderPanel(suggestion({ status: "failed" }), []);
    expect(await screen.findByText(/could not suggest a resolution/)).toBeInTheDocument();
  });

  it("shows options read-only to a viewer, with placeholders, a link option and past preferences", async () => {
    const { user } = renderPanel(
      suggestion({
        instruction: "keep it short",
        my_outcome: "rejected_meaning",
        preferences: [{ user_id: "u1", full_name: "Riya", option_index: 1 }],
      }),
      [],
    );
    const panel = await screen.findByRole("region", { name: "Suggested solutions" });
    expect(within(panel).getByText("Regenerated with: “keep it short”")).toBeInTheDocument();
    expect(within(panel).getByText("[TBD — confirm]", { selector: "mark" })).toBeInTheDocument();
    expect(within(panel).getByText(/records a link · 60%/)).toBeInTheDocument();
    expect(within(panel).getByText(/Riya ✓/)).toBeInTheDocument();
    expect(within(panel).getByText("To fill in before a change can open: the timeout.")).toBeInTheDocument();
    expect(within(panel).getByText("Your response: rejected meaning.")).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /Defer/ })).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("radio", { name: /^B/ }));
    expect(within(panel).queryByText(/To fill in/)).not.toBeInTheDocument();
  });

  it("lets a commenter respond without opening a change", async () => {
    const { user, calls } = renderPanel(suggestion(), ["req.comment"], {
      "POST /api/v1/suggestions/s1/feedback": { feedback: { id: "fb", action: "deferred", option_index: null }, prefill: null, suggestion: null },
    });
    const panel = await screen.findByRole("region", { name: "Suggested solutions" });
    expect(await within(panel).findByRole("button", { name: /Defer/ })).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /Accept A/ })).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: /Defer/ }));
    expect(await screen.findByText("Recorded")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toMatchObject({
      action: "deferred",
      option_index: null,
    });
  });

  it("edits an option, opens a pre-filled change with the issue it resolves, and cancels an edit", async () => {
    const { user, calls } = renderPanel(suggestion(), ["req.comment", "rcr.open"], {
      "POST /api/v1/suggestions/s1/feedback": {
        feedback: { id: "fb", action: "accepted_edited", option_index: 0 },
        prefill: {
          kind: "change_request",
          requirement_id: "r1",
          proposed_body: "x",
          source_suggestion_id: "s1",
          finding_id: "f1",
          issue_id: "i1",
          issue_number: 7,
          tbd_slots: [],
        },
        suggestion: null,
      },
    });
    const panel = await screen.findByRole("region", { name: "Suggested solutions" });
    expect(await within(panel).findByRole("group", { name: "Diff for option A" })).toBeInTheDocument();
    await user.click(await within(panel).findByRole("button", { name: "Edit A first" }));
    const wording = within(panel).getByRole("textbox", { name: "Your wording" });
    expect(within(panel).queryByRole("group", { name: "Diff for option A" })).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Cancel" }));
    expect(within(panel).queryByRole("textbox", { name: "Your wording" })).not.toBeInTheDocument();

    await user.click(within(panel).getByRole("button", { name: "Edit A first" }));
    await user.clear(within(panel).getByRole("textbox", { name: "Your wording" }));
    expect(within(panel).getByRole("button", { name: "Accept edited text → open change" })).toBeDisabled();
    await user.type(within(panel).getByRole("textbox", { name: "Your wording" }), "Sessions end after 20 minutes.");
    expect(wording).not.toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Accept edited text → open change" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")?.body))).toMatchObject({
      action: "accepted_edited",
      final_text: "Sessions end after 20 minutes.",
    });
  });

  it("opens a pre-filled post for a proposal without a requirement", async () => {
    const { user } = renderPanel(suggestion(), ["req.comment", "req.propose"], {
      "POST /api/v1/suggestions/s1/feedback": {
        feedback: { id: "fb", action: "accepted", option_index: 0 },
        prefill: {
          kind: "post",
          requirement_id: "r1",
          proposed_body: "x",
          source_suggestion_id: "s1",
          finding_id: "f1",
          issue_id: null,
          issue_number: null,
          tbd_slots: [],
        },
        suggestion: null,
      },
    });
    await user.click(await screen.findByRole("button", { name: "Accept A → open change" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
  });

  it("opens a change without an issue, and reports a refused response", async () => {
    const { user, fetchMock } = renderPanel(suggestion(), ["req.comment", "rcr.open"], {
      "POST /api/v1/suggestions/s1/feedback": [409, { error: { code: "decided", message: "Already decided" } }],
    });
    await user.click(await screen.findByRole("button", { name: "Infeasible".toLowerCase() }));
    expect(await screen.findByText("Already decided")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") return new Response("garbled", { status: 200 });
      return String(input).includes("permissions")
        ? new Response(JSON.stringify(myPermissions(["req.comment", "rcr.open"])))
        : String(input).includes("suggestions")
          ? new Response(JSON.stringify(suggestion()))
          : new Response(JSON.stringify(finding()));
    });
    await user.click(screen.getByRole("button", { name: "Mark A as my preference" }));
    expect(await screen.findByText("Could not record it")).toBeInTheDocument();

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        return new Response(
          JSON.stringify({
            feedback: { id: "fb", action: "accepted", option_index: 0 },
            prefill: {
              kind: "change_request",
              requirement_id: "r1",
              proposed_body: "x",
              source_suggestion_id: "s1",
              finding_id: "f1",
              issue_id: null,
              issue_number: null,
              tbd_slots: [],
            },
            suggestion: null,
          }),
        );
      }
      return String(input).includes("permissions")
        ? new Response(JSON.stringify(myPermissions(["req.comment", "rcr.open"])))
        : String(input).includes("suggestions")
          ? new Response(JSON.stringify(suggestion()))
          : new Response(JSON.stringify(finding()));
    });
    await user.click(screen.getByRole("button", { name: "Accept A → open change" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
  });

  it("marks a preference and regenerates only with a real instruction", async () => {
    const { user, calls } = renderPanel(suggestion(), ["req.comment"], {
      "POST /api/v1/suggestions/s1/feedback": { feedback: { id: "fb", action: "prefer", option_index: 1 }, prefill: null, suggestion: null },
      "POST /api/v1/findings/f1/suggestions/regenerate": suggestion({ instruction: "keep 30 minutes" }),
    });
    const panel = await screen.findByRole("region", { name: "Suggested solutions" });
    await user.click(within(panel).getByRole("radio", { name: /^B/ }));
    await user.click(await within(panel).findByRole("button", { name: "Mark B as my preference" }));
    expect(await screen.findByText("Option B marked as your preference")).toBeInTheDocument();

    const field = within(panel).getByRole("textbox", { name: /Regenerate with instruction/ });
    await user.type(field, "ab");
    await user.click(within(panel).getByRole("button", { name: "Regenerate" }));
    expect(calls.some((c) => c.path.includes("regenerate"))).toBe(false);
    await user.type(field, "c keep 30 minutes");
    await user.click(within(panel).getByRole("button", { name: "Regenerate" }));
    expect(await within(panel).findByText(/Regenerated with: “keep 30 minutes”/)).toBeInTheDocument();
  });
});
