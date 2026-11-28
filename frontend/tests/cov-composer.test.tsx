// Coverage for the requirement composer, its EARS slots, preview and authoring aids
// (US-30, US-36, US-45, US-51, FR-81).
import { afterEach, describe, expect, it, vi } from "vitest";
import { useEffect } from "react";
import { Route, Routes, useNavigate } from "react-router-dom";
import { lint, segments, type LintCatalogue } from "../src/features/composer/authoring";
import { AuthoringPanel, GhostMap } from "../src/features/composer/AuthoringPanel";
import { cleanFields, EMPTY_FIELDS, type EarsTemplate } from "../src/features/composer/api";
import { ComposerPage } from "../src/features/composer/ComposerPage";
import { missingSlots, renderStatement } from "../src/features/composer/ears";
import { PreviewPane } from "../src/features/composer/PreviewPane";
import { SlotFields } from "../src/features/composer/SlotFields";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({ user: { id: "u-me", full_name: "Me" }, token: "t", loading: false }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const ALWAYS: EarsTemplate = {
  template: "ubiquitous",
  chip: "Always",
  pattern: "The {system} shall {response}.",
  slots: [
    { key: "system", label: "System", placeholder: "app" },
    { key: "response", label: "Response", placeholder: "do" },
  ],
  example: "The app shall do.",
};
const FREE: EarsTemplate = {
  template: "free_text",
  chip: "Free text",
  pattern: "{statement}",
  slots: [{ key: "statement", label: "Statement", placeholder: "Write it" }],
  example: "Anything.",
};
const EVENT: EarsTemplate = {
  template: "event_driven",
  chip: "When…",
  pattern: "When {trigger}, the {system} shall {response}.",
  slots: [
    { key: "trigger", label: "Trigger", placeholder: "t" },
    { key: "system", label: "System", placeholder: "s" },
    { key: "response", label: "Response", placeholder: "r" },
  ],
  example: "When x, the y shall z.",
};
const TEMPLATES = [EVENT, ALWAYS, FREE];
const ROUTE = { route: "/w/w1/p/p1/new", path: "/w/:workspaceId/p/:projectId/new" };
const member = (id: string, name: string, group: string | null = null) => ({
  user: { id, full_name: name, email: `${id}@x` },
  role: { id: "r", name: "Dev", is_default: true },
  stakeholder_group: group,
  joined_at: "",
});

function api(extra: Record<string, unknown> = {}, granted = ["req.propose"]) {
  return mockApi({
    "GET /api/v1/me/permissions": { role: { name: "Dev" }, permissions: granted, protected_only: [] },
    "GET /api/v1/composer/templates": TEMPLATES,
    "GET /api/v1/workspaces/w1/members": [member("u-me", "Me", "Payments"), member("u-riya", "Riya")],
    "GET /api/v1/projects/p1/channels": [
      { id: "c1", name: "general", archived_at: null },
      { id: "c2", name: "old", archived_at: "2026-01-01" },
    ],
    "GET /api/v1/me/drafts": [],
    ...extra,
  });
}

const fill = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("ears and fields helpers", () => {
  it("cleans free text as written and treats unknown slots as empty", () => {
    expect(renderStatement(FREE, { statement: "  Keep   spacing.  " })).toBe("Keep   spacing.");
    expect(missingSlots(ALWAYS, {})).toEqual(["System", "Response"]);
    expect(renderStatement({ ...ALWAYS, pattern: "The {system} shall {response} {extra}." }, { system: "a", response: "b" })).toBe(
      "The a shall b .",
    );
    expect(cleanFields({ ...EMPTY_FIELDS, slots: { trigger: "x" } }, null, { draft: true }).slots).toEqual({});
  });
});

describe("SlotFields", () => {
  it("draws a statement box for free text and skips slots the template does not define", () => {
    const onChange = vi.fn();
    renderWithProviders(
      <SlotFields template={{ ...FREE, pattern: "{statement} {unknown}" }} slots={{}} onChange={onChange} />,
    );
    const box = screen.getByLabelText("Statement");
    expect(box.tagName).toBe("TEXTAREA");
    expect(box).toHaveValue("");
    fireEvent.change(box, { target: { value: "x" } });
    expect(onChange).toHaveBeenCalledWith("statement", "x");
    expect(screen.queryByLabelText("unknown")).not.toBeInTheDocument();
  });
});

describe("PreviewPane", () => {
  it("shows unnumbered hints and loading", () => {
    renderWithProviders(
      <PreviewPane
        statement={null}
        missing={["System"]}
        similarLoading
        similar={[{ requirement_id: "r", label: null, state: "Under_Review", preview: "x", similarity: 0.5 }]}
      />,
    );
    expect(screen.getByText("Unnumbered")).toBeInTheDocument();
    expect(screen.getByText("Under Review")).toBeInTheDocument();
    expect(screen.getByText("Looking…")).toBeInTheDocument();
    expect(screen.getByText("Fill in: System")).toBeInTheDocument();
  });
});

describe("ComposerPage (US-30)", () => {
  it("shows loading while permissions load", () => {
    api();
    renderWithProviders(<ComposerPage />, ROUTE);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("fills every field, adds and removes criteria, and proposes with Ctrl+Enter", async () => {
    const { calls } = api({
      "POST /api/v1/projects/p1/requirements": [
        201,
        { message: { channel_id: "c1" }, requirement: { source_req_id: null }, analysis_run_id: "r" },
      ],
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    await user.click(await screen.findByRole("radio", { name: /Always/ }));
    fill("System", "app");
    fill("Response", "work");
    await user.selectOptions(screen.getByLabelText("Type"), "constraint");
    await user.selectOptions(screen.getByLabelText("Priority"), "could");
    await waitFor(() => expect(screen.getByLabelText("Group")).toHaveAttribute("placeholder", "Payments"));
    fill("Group", " Ops ");
    await screen.findByRole("option", { name: "Riya" });
    expect(screen.queryByRole("option", { name: "Me" })).toHaveValue("");
    await user.selectOptions(screen.getByLabelText("Owner"), "u-riya");
    await user.selectOptions(screen.getByLabelText("Owner"), "");
    await user.selectOptions(screen.getByLabelText("Owner"), "u-riya");
    fill(/Tags/, "a, b");
    fill("Rationale", "Because");
    expect(screen.queryByRole("option", { name: "#old" })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Post in"), "c1");
    await user.selectOptions(screen.getByLabelText("Post in"), "");

    await user.click(screen.getByRole("button", { name: "+ Criterion" }));
    await user.click(screen.getByRole("button", { name: "+ Criterion" }));
    const first = screen.getByRole("group", { name: "Criterion 1" });
    fireEvent.change(within(first).getByLabelText("Given"), { target: { value: "g" } });
    fireEvent.change(within(first).getByLabelText("When"), { target: { value: "w" } });
    fireEvent.change(within(first).getByLabelText("Then"), { target: { value: "t" } });
    await user.click(screen.getByRole("button", { name: "Remove criterion 2" }));

    fireEvent.keyDown(screen.getByLabelText("System"), { key: "Enter", ctrlKey: true });
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    const body = JSON.parse(String(calls.find((c) => c.path.endsWith("/requirements"))!.body));
    expect(body).toMatchObject({
      fields: {
        template: "ubiquitous",
        type: "constraint",
        priority: "could",
        stakeholder_group: "Ops",
        owner_id: "u-riya",
        tags: ["a", "b"],
        rationale: "Because",
        channel_id: null,
        acceptance_criteria: [{ given: "g", when: "w", then: "t" }],
      },
      supersedes: null,
      source_suggestion_id: null,
    });
  });

  it("ignores Enter without Ctrl and offers no more than ten criteria", async () => {
    const { calls } = api();
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    await user.click(await screen.findByRole("radio", { name: /Always/ }));
    fill("System", "app");
    fill("Response", "work");
    fireEvent.keyDown(screen.getByLabelText("System"), { key: "Enter" });
    fireEvent.keyDown(screen.getByLabelText("System"), { key: "Enter", metaKey: true });
    for (let i = 0; i < 10; i++) await user.click(screen.getByRole("button", { name: "+ Criterion" }));
    expect(screen.queryByRole("button", { name: "+ Criterion" })).not.toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/requirements"))).toBe(true));
  });

  it("reports a refused proposal, and a generic failure", async () => {
    const { fetchMock } = api({
      "POST /api/v1/projects/p1/requirements": [409, { error: { code: "x", message: "Project in setup" } }],
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    await user.click(await screen.findByRole("radio", { name: /Always/ }));
    fill("System", "app");
    fill("Response", "work");
    await user.click(screen.getByRole("button", { name: /Propose requirement/ }));
    expect(await screen.findByText("Project in setup")).toBeInTheDocument();
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === "POST" && String(input).endsWith("/requirements")
        ? new Response("{bad", { status: 201 })
        : original(input, init),
    );
    await user.click(screen.getByRole("button", { name: /Propose requirement/ }));
    expect(await screen.findByText("Could not propose it")).toBeInTheDocument();
  });

  it("says when a draft save fails", async () => {
    api({ "POST /api/v1/me/drafts": [500, { error: { code: "x", message: "down" } }] });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    await screen.findByLabelText("Trigger");
    fill("Trigger", "x");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Draft not saved — check your connection")).toBeInTheDocument();
  });

  it("resumes the latest of several saved drafts", async () => {
    const draft = (id: string, fields: Record<string, unknown>) => ({
      id,
      project_id: "p1",
      fields,
      preview: null,
      updated_at: "x",
    });
    api({
      "GET /api/v1/me/drafts": [
        draft("d1", { ...EMPTY_FIELDS, template: "ubiquitous", slots: { system: "app", response: "run" }, tags: ["x", "y"] }),
        draft("d2", { template: "ubiquitous" }),
        { ...draft("d3", {}), project_id: "other" },
      ],
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    expect(await screen.findByText(/You have 2 saved drafts\./)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume the latest" }));
    expect(screen.getByText("Draft saved ✓")).toBeInTheDocument();
    expect(screen.getByLabelText("System")).toHaveValue("app");
    expect(screen.getByLabelText(/Tags/)).toHaveValue("x, y");
  });

  it("resumes a draft saved without slots or tags", async () => {
    api({
      "GET /api/v1/me/drafts": [
        {
          id: "d1",
          project_id: "p1",
          fields: { template: "ubiquitous", type: null, priority: null },
          preview: null,
          updated_at: "x",
        },
      ],
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    expect(await screen.findByText(/You have 1 saved draft\./)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume the latest" }));
    expect(screen.getByLabelText("System")).toHaveValue("");
    expect(screen.getByLabelText(/Tags/)).toHaveValue("");
    // Without a type and priority the draft cannot be proposed, even once the sentence is whole.
    fill("System", "app");
    fill("Response", "work");
    expect(screen.getByRole("button", { name: /Propose requirement/ })).toBeDisabled();
  });

  it("proposes once while a proposal is in flight", async () => {
    const { fetchMock } = api();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const original = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input, init) => {
      if (init?.method === "POST" && String(input).endsWith("/requirements")) {
        await gate;
        return new Response(JSON.stringify({ error: { code: "x", message: "late" } }), { status: 409 });
      }
      return original(input, init);
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    await user.click(await screen.findByRole("radio", { name: /Always/ }));
    fill("System", "app");
    fill("Response", "work");
    const propose = screen.getByRole("button", { name: /Propose requirement/ });
    await user.click(propose);
    await waitFor(() => expect(propose).toHaveAttribute("aria-busy", "true"));
    fireEvent.keyDown(screen.getByLabelText("System"), { key: "Enter", ctrlKey: true });
    release();
    expect(await screen.findByText("late")).toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/requirements"))).toHaveLength(1);
  });

  it("names no template before the templates load and falls back to the member's group placeholder", async () => {
    mockApi({ "GET /api/v1/me/permissions": { role: null, permissions: ["req.propose"], protected_only: [] } });
    renderWithProviders(<ComposerPage />, ROUTE);
    expect(await screen.findByText("Fill in: a template")).toBeInTheDocument();
    expect(screen.getByLabelText("Group")).toHaveAttribute("placeholder", "Your group");
    expect(screen.getByLabelText("Type")).toHaveValue("functional");
  });

  it("shows an empty type and priority, and uses the AI wording", async () => {
    api({
      "GET /api/v1/lint/catalogue": { version: 1, entries: [] },
      "POST /api/v1/projects/p1/improve-wording": {
        original: "x",
        proposed: "The app shall work.",
        template: "free_text",
        changes: [],
        tbd_slots: [],
        lint_before: 50,
        lint_after: 90,
        label: "AI",
      },
    });
    const { user } = renderWithProviders(<ComposerPage />, ROUTE);
    fireEvent.change(await screen.findByLabelText("Type"), { target: { value: "" } });
    expect(screen.getByLabelText("Type")).toHaveValue("functional");
    fill("Trigger", "something");
    await user.click(screen.getByRole("button", { name: /Improve wording/ }));
    await user.click(await screen.findByRole("button", { name: "Accept" }));
    expect(screen.getByLabelText("Statement")).toHaveValue("The app shall work.");
  });

  it("opens prefilled from an accepted suggestion and proposes it as superseding", async () => {
    const { calls } = api({
      "POST /api/v1/projects/p1/requirements": [
        201,
        { message: { channel_id: "c1" }, requirement: { source_req_id: "REQ-9" }, analysis_run_id: "r" },
      ],
    });
    function Start() {
      const navigate = useNavigate();
      useEffect(() => {
        navigate("/w/w1/p/p1/new", {
          state: {
            prefill: {
              kind: "post",
              requirement_id: "r-old",
              proposed_body: "The app shall be fast.",
              source_suggestion_id: "s1",
              finding_id: "f1",
              issue_id: null,
              issue_number: null,
              tbd_slots: [],
            },
          },
        });
      }, [navigate]);
      return null;
    }
    const { user } = renderWithProviders(
      <Routes>
        <Route path="/start" element={<Start />} />
        <Route path="/w/:workspaceId/p/:projectId/new" element={<ComposerPage />} />
        <Route path="*" element={<p>channel opened</p>} />
      </Routes>,
      { route: "/start" },
    );
    expect(await screen.findByLabelText("Statement")).toHaveValue("The app shall be fast.");
    await user.click(screen.getByRole("button", { name: /Propose requirement/ }));
    expect(await screen.findByText("channel opened")).toBeInTheDocument();
    expect(await screen.findByText("REQ-9 proposed — live analysis started")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.path.endsWith("/requirements"))!.body))).toMatchObject({
      supersedes: "r-old",
      source_suggestion_id: "s1",
    });
  });
});

const CATALOGUE: LintCatalogue = {
  version: 1,
  entries: [
    { id: "a.err", category: "tbd", pattern: "\\bTBD\\b", message: "Placeholder.", hint: "Fill.", severity: "error" },
    { id: "b.info", category: "style", pattern: "\\bshould\\b", message: "Weak verb.", hint: "Use shall.", severity: "info" },
    { id: "c.warn", category: "vague", pattern: "\\bfast\\b", message: "Vague.", hint: "Number.", severity: "warning" },
    { id: "d.bad", category: "x", pattern: "(", message: "Broken.", hint: "", severity: "info" },
    { id: "e.empty", category: "x", pattern: "z*", message: "Empty.", hint: "", severity: "info" },
    { id: "f.dup", category: "vague", pattern: "\\bfast\\b", message: "Vague too.", hint: "", severity: "info" },
    { id: "g.long", category: "vague", pattern: "\\bfast now\\b", message: "Longer.", hint: "", severity: "info" },
  ],
};

describe("lint edge cases", () => {
  it("skips patterns that do not compile or match nothing, and orders ties by end then rule", () => {
    const result = lint("It should be fast now. TBD", CATALOGUE);
    expect(result.issues.map((issue) => issue.ruleId)).toEqual(["b.info", "c.warn", "f.dup", "g.long", "a.err"]);
    expect(result.quality).toBe("fair");
    const parts = segments("It should be fast now. TBD", result.issues);
    expect(parts.map((part) => part.text)).toEqual(["It ", "should", " be ", "fast", " now. ", "TBD"]);
  });
});

describe("AuthoringPanel (US-51)", () => {
  const render = (text = "It should be fast. TBD", requirementId?: string) => {
    const onUse = vi.fn();
    return {
      onUse,
      ...renderWithProviders(
        <AuthoringPanel projectId="p1" text={text} requirementId={requirementId} onUseWording={onUse} />,
      ),
    };
  };
  const preflight = (over: Record<string, unknown>) => ({
    status: "done",
    likely_findings: [],
    compared: [],
    llm_calls: 1,
    budget: { remaining: 3, monthly: 10 },
    label: "AI",
    ...over,
  });

  it("shows every lint severity and the poor and fair meters", async () => {
    mockApi({ "GET /api/v1/lint/catalogue": CATALOGUE });
    render();
    const meter = await screen.findByLabelText(/^Quality Fair/);
    expect(meter).toBeInTheDocument();
    expect(screen.getByText(/✕ error/)).toBeInTheDocument();
    expect(screen.getByText(/⚠ warning/)).toBeInTheDocument();
    expect(screen.getAllByText(/i info/).length).toBeGreaterThan(0);
  });

  it("says when there are no hints, and nothing for blank text", async () => {
    mockApi({ "GET /api/v1/lint/catalogue": CATALOGUE });
    const { rerender } = render("All good here.");
    expect(await screen.findByText("✓ No lint hints.")).toBeInTheDocument();
    rerender(<AuthoringPanel projectId="p1" text="   " onUseWording={vi.fn()} />);
    expect(await screen.findByText("Start writing to see hints.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run check" })).toBeDisabled();
  });

  it("explains every pre-flight outcome", async () => {
    const { fetchMock } = mockApi({ "GET /api/v1/lint/catalogue": { version: 1, entries: [] } });
    const answer = (body: unknown, status = 200) =>
      fetchMock.mockImplementationOnce(async () => new Response(JSON.stringify(body), { status }));
    const { user } = render("The app shall go.", "req-1");
    const run = screen.getByRole("button", { name: "Run check" });

    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    fetchMock.mockImplementationOnce(async () => {
      await gate;
      return new Response(JSON.stringify(preflight({ status: "unavailable", budget: { remaining: null, monthly: 0 } })));
    });
    await user.click(run);
    expect(await screen.findByRole("button", { name: "Checking…" })).toBeDisabled();
    release();
    expect(await screen.findByText("No AI model is configured: only the lint ran.")).toBeInTheDocument();
    expect(screen.getByText("No monthly limit on this project.")).toBeInTheDocument();
    expect(screen.queryByText(/No likely issues/)).not.toBeInTheDocument();
    const sent = fetchMock.mock.calls[fetchMock.mock.calls.length - 1][1]!;
    expect(JSON.parse(String(sent.body))).toEqual({ text: "The app shall go.", requirement_id: "req-1" });

    answer(preflight({ status: "budget" }));
    await user.click(run);
    expect(await screen.findByText("This month’s AI budget is used up.")).toBeInTheDocument();
    expect(screen.getByText("3 of 10 analyses left this month.")).toBeInTheDocument();

    answer(
      preflight({
        status: "partial",
        likely_findings: [
          { category: "Conflicting", requirement_id: "r1", label: "R-1", confidence: 0.8, rationale: "a", low_confidence: false },
          { category: "Ambiguous", requirement_id: null, label: null, confidence: 0.4, rationale: "b", low_confidence: true },
        ],
      }),
    );
    await user.click(run);
    expect(await screen.findByText("Some comparisons could not be completed.")).toBeInTheDocument();
    expect(screen.getByText("✕ Likely conflicting")).toBeInTheDocument();
    expect(screen.getByText("! Likely ambiguous")).toBeInTheDocument();
    expect(screen.getByText(/in the wording · 40% \(low confidence\)/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /1 requirement it may affect/ })).toBeInTheDocument();

    answer({ error: { code: "x", message: "Pre-flight is off" } }, 403);
    await user.click(run);
    expect(await screen.findByText("Pre-flight is off")).toBeInTheDocument();
  });

  it("shows the wording's placeholders and changes, and dismisses it; reports a refusal", async () => {
    const { fetchMock } = mockApi({ "GET /api/v1/lint/catalogue": { version: 1, entries: [] } });
    fetchMock.mockImplementationOnce(async () => new Response(JSON.stringify({ version: 1, entries: [] })));
    const { user, onUse } = render("x");
    fetchMock.mockImplementationOnce(
      async () =>
        new Response(
          JSON.stringify({
            original: "x",
            proposed: "The <system> shall x.",
            template: "ubiquitous",
            changes: ["Added a subject"],
            tbd_slots: ["system"],
            lint_before: 40,
            lint_after: 80,
            label: "AI",
          }),
        ),
    );
    await user.click(screen.getByRole("button", { name: /Improve wording/ }));
    expect(await screen.findByText("Fill in before proposing: system.")).toBeInTheDocument();
    expect(screen.getByText("Added a subject")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText("Added a subject")).not.toBeInTheDocument();
    expect(onUse).not.toHaveBeenCalled();

    fetchMock.mockImplementationOnce(
      async () => new Response(JSON.stringify({ error: { code: "x", message: "AI unavailable" } }), { status: 503 }),
    );
    await user.click(screen.getByRole("button", { name: /Improve wording/ }));
    expect(await screen.findByText("AI unavailable")).toBeInTheDocument();
  });

  it("lays out several linked requirements on the ghost map", () => {
    renderWithProviders(
      <GhostMap
        findings={[
          { category: "Conflicting", requirement_id: "a", label: "A", confidence: 1, rationale: "", low_confidence: false },
          { category: "Duplicate", requirement_id: "b", label: "B", confidence: 1, rationale: "", low_confidence: false },
        ]}
      />,
    );
    expect(screen.getByRole("img", { name: /2 requirements it may affect/ })).toBeInTheDocument();
    expect(document.querySelector(".ghost-edge-conflict")).not.toBeNull();
    expect(document.querySelector(".ghost-edge")).not.toBeNull();
  });
});
