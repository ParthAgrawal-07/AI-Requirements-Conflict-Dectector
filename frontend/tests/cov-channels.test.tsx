// Coverage for channels: the list, a channel, messages, the composer, threads and result cards
// (US-28, US-29, US-31, US-56).
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, type InfiniteData } from "@tanstack/react-query";
import { ChannelList } from "../src/features/channels/ChannelList";
import { ChannelView } from "../src/features/channels/ChannelView";
import { Composer } from "../src/features/channels/Composer";
import { MessageItem } from "../src/features/channels/MessageItem";
import { MessageList, VIRTUALIZE_AFTER } from "../src/features/channels/MessageList";
import { ResultCard } from "../src/features/channels/ResultCard";
import { Thread } from "../src/features/channels/Thread";
import { upsertMessage, type Message, type MessagePage } from "../src/features/channels/api";
import { segments } from "../src/features/channels/mentions";
import type { AnalysisRun } from "../src/features/channels/runs";
import { ApiError } from "../src/api/client";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

vi.mock("../src/app/auth", async (original) => ({
  ...(await original<typeof import("../src/app/auth")>()),
  useAuth: () => ({ user: { id: "u-me", full_name: "Me" }, token: "t", loading: false }),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const RIYA = "11111111-1111-4111-8111-111111111111";
const GONE = "22222222-2222-4222-8222-222222222222";
const member = (id: string, name: string) => ({
  user: { id, full_name: name, email: `${id}@acme.in` },
  role: { id: "r", name: "Developer", is_default: true },
  stakeholder_group: null,
  joined_at: "2026-10-01T00:00:00Z",
});
const MEMBERS = [member("u-me", "Me"), member(RIYA, "Riya Kapoor"), member("u-arjun", "Arjun Mehta")];
const CHANNEL = {
  id: "c1",
  project_id: "p1",
  name: "general",
  topic: null,
  is_private: false,
  is_default: false,
  archived_at: null,
  created_by: null,
  created_at: "2026-10-01T00:00:00Z",
  unread_count: 0,
  last_message_at: null,
};
let seq = 0;
const message = (overrides: Partial<Message> = {}): Message => ({
  id: `m${++seq}`,
  channel_id: "c1",
  parent_id: null,
  kind: "chat",
  body: "hello",
  author: { id: "u-arjun", full_name: "Arjun Mehta", is_member: true },
  mentions: [],
  created_at: "2026-10-24T10:42:00Z",
  edited_at: null,
  deleted: false,
  reply_count: 0,
  last_reply_at: null,
  cursor: `cur-${seq}`,
  ...overrides,
});
const perms = (permissions: string[]) => ({
  "GET /api/v1/me/permissions": { role: { name: "Dev" }, permissions, protected_only: [] },
});
const err = (status: number, message: string, details: unknown[] = []) => [
  status,
  { error: { code: "x", message, details } },
];
const notJson = async () => new Response("{bad", { status: 200 });
const VIEW = { route: "/w/w1/p/p1/channels/c1", path: "/w/:workspaceId/p/:projectId/channels/:channelId" };

describe("segments", () => {
  it("names unknown members and keeps text between mentions", () => {
    expect(segments(`a <@${GONE}> b <@${RIYA}>`, new Map([[RIYA, "Riya"]]))).toEqual([
      { kind: "text", text: "a " },
      { kind: "mention", userId: GONE, name: "unknown member" },
      { kind: "text", text: " b " },
      { kind: "mention", userId: RIYA, name: "Riya" },
    ]);
  });
});

describe("ChannelList (US-28)", () => {
  it("says when the channels cannot be loaded", async () => {
    mockApi(perms([]));
    renderWithProviders(<ChannelList workspaceId="w1" projectId="p1" />);
    expect(await screen.findByText("Channels unavailable")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New channel" })).not.toBeInTheDocument();
  });

  it("creates a private channel and opens it", async () => {
    const { calls } = mockApi({
      ...perms(["channel.manage"]),
      "GET /api/v1/projects/p1/channels": [],
      "POST /api/v1/projects/p1/channels": [201, { ...CHANNEL, id: "c9" }],
    });
    const { user } = renderWithProviders(<ChannelList workspaceId="w1" projectId="p1" />, {
      route: "/w/w1/p/p1",
      path: "/w/:workspaceId/p/:projectId",
    });
    await user.click(await screen.findByRole("button", { name: "New channel" }));
    const drawer = screen.getByRole("dialog", { name: "New channel" });
    await user.type(within(drawer).getByLabelText("Name"), "sec");
    await user.type(within(drawer).getByLabelText("Topic (optional)"), "Security");
    await user.click(within(drawer).getByLabelText(/Private/));
    await user.click(within(drawer).getByRole("button", { name: "Create channel" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({
      name: "sec",
      topic: "Security",
      is_private: true,
    });
  });

  it("shows the name's field error, the message, a generic failure, and closes", async () => {
    const { fetchMock } = mockApi({
      ...perms(["channel.manage"]),
      "GET /api/v1/projects/p1/channels": [],
      "POST /api/v1/projects/p1/channels": err(422, "Invalid", [{ field: "body.name", message: "Name taken" }]),
    });
    const { user } = renderWithProviders(<ChannelList workspaceId="w1" projectId="p1" />);
    await user.click(await screen.findByRole("button", { name: "New channel" }));
    const drawer = screen.getByRole("dialog", { name: "New channel" });
    await user.type(within(drawer).getByLabelText("Name"), "general");
    await user.click(within(drawer).getByRole("button", { name: "Create channel" }));
    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Name taken");

    fetchMock.mockImplementationOnce(async () => new Response(JSON.stringify({ error: { code: "x", message: "Too many" } }), { status: 429 }));
    await user.click(within(drawer).getByRole("button", { name: "Create channel" }));
    expect(await within(drawer).findByRole("alert")).toHaveTextContent("Too many");

    fetchMock.mockImplementationOnce(notJson);
    await user.click(within(drawer).getByRole("button", { name: "Create channel" }));
    expect(await within(drawer).findByRole("alert")).toHaveTextContent("The channel could not be created.");

    await user.click(within(drawer).getByRole("button", { name: /close/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

function viewRoutes(messages: Message[], extra: Record<string, unknown> = {}) {
  return {
    "GET /api/v1/channels/c1": CHANNEL,
    "GET /api/v1/workspaces/w1/members": MEMBERS,
    "GET /api/v1/channels/c1/messages": { items: messages, next_cursor: null },
    ...perms(["message.post", "channel.manage"]),
    "POST /api/v1/channels/c1/read": [204, null],
    ...extra,
  };
}

describe("ChannelView (US-28, US-29)", () => {
  it("says when the channel is missing or failed to load", async () => {
    mockApi({});
    renderWithProviders(<ChannelView />, VIEW);
    expect(await screen.findByRole("alert")).toHaveTextContent("This channel does not exist or is private.");
  });

  it("says when the channel failed for another reason", async () => {
    mockApi({ "GET /api/v1/channels/c1": err(500, "down") });
    renderWithProviders(<ChannelView />, VIEW);
    expect(await screen.findByRole("alert")).toHaveTextContent("The channel could not be loaded.");
  });

  it("shows a private channel's badge and topic, and archives it after confirming", async () => {
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    const { calls } = mockApi(
      viewRoutes([], {
        "GET /api/v1/channels/c1": { ...CHANNEL, is_private: true, topic: "Secrets" },
        "POST /api/v1/channels/c1/archive": { ...CHANNEL, is_private: true, archived_at: "2026-11-01T00:00:00Z" },
      }),
    );
    const { user } = renderWithProviders(<ChannelView />, VIEW);
    expect(await screen.findByText("(private channel)", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Private")).toBeInTheDocument();
    expect(screen.getByText("Secrets")).toBeInTheDocument();
    const archive = await screen.findByRole("button", { name: "Archive" });
    await user.click(archive);
    expect(calls.some((c) => c.path.endsWith("/archive"))).toBe(false);

    confirm.mockReturnValue(true);
    await user.click(archive);
    expect(await screen.findByText(/This channel is archived/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: /Message #general/ })).not.toBeInTheDocument();
  });

  it("reports a failed archive", async () => {
    vi.stubGlobal("confirm", () => true);
    mockApi(viewRoutes([], { "POST /api/v1/channels/c1/archive": err(403, "Only managers") }));
    const { user } = renderWithProviders(<ChannelView />, VIEW);
    await user.click(await screen.findByRole("button", { name: "Archive" }));
    expect(await screen.findByText("Only managers")).toBeInTheDocument();
  });

  it("opens a linked thread, falls back to nothing for an unknown one, and closes it", async () => {
    const root = message({ id: "root", reply_count: 1, body: "root msg" });
    mockApi(
      viewRoutes([root], {
        "GET /api/v1/messages/root/thread": [root, message({ id: "r1", parent_id: "root", body: "a reply" })],
      }),
    );
    const { user } = renderWithProviders(<ChannelView />, { ...VIEW, route: `${VIEW.route}?thread=root` });
    const drawer = await screen.findByRole("dialog", { name: "Thread" });
    expect(await within(drawer).findByText("a reply")).toBeInTheDocument();
    await user.click(within(drawer).getByRole("button", { name: /close/i }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("shows nothing in the drawer for a thread link to an unknown message, with no members loaded", async () => {
    mockApi({
      "GET /api/v1/channels/c1": CHANNEL,
      "GET /api/v1/channels/c1/messages": { items: [], next_cursor: null },
      ...perms([]),
    });
    renderWithProviders(<ChannelView />, { ...VIEW, route: `${VIEW.route}?thread=nope` });
    expect(await screen.findByText("No messages yet. Say hello.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  });

  it("opens no thread while the messages are unavailable", async () => {
    mockApi({ "GET /api/v1/channels/c1": CHANNEL, ...perms([]) });
    renderWithProviders(<ChannelView />, { ...VIEW, route: `${VIEW.route}?thread=root` });
    expect(await screen.findByText("The messages could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("offers no archive for the default channel", async () => {
    mockApi(viewRoutes([], { "GET /api/v1/channels/c1": { ...CHANNEL, is_default: true } }));
    renderWithProviders(<ChannelView />, VIEW);
    expect(await screen.findByRole("combobox", { name: "Message #general" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  });
});

describe("MessageList", () => {
  it("shows loading, then an error", async () => {
    mockApi({ "GET /api/v1/channels/c1/messages": err(500, "down") });
    renderWithProviders(<MessageList channelId="c1" members={MEMBERS} canPost onOpenThread={vi.fn()} />);
    expect(screen.getByText("Loading messages…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The messages could not be loaded.");
  });

  it("loads older messages with the cursor and unpins on scroll", async () => {
    const newer = message({ body: "newer" });
    const older = message({ body: "older" });
    const { calls } = mockApi({
      // The older page first: the mock takes the first key whose path matches.
      "GET /api/v1/channels/c1/messages?before=cur-x&limit=50": { items: [older], next_cursor: null },
      "GET /api/v1/channels/c1/messages": { items: [newer], next_cursor: "cur-x" },
    });
    const { user } = renderWithProviders(
      <MessageList channelId="c1" members={MEMBERS} canPost onOpenThread={vi.fn()} />,
    );
    const log = await screen.findByRole("log", { name: "Messages" });
    fireEvent.scroll(log);
    await user.click(screen.getByRole("button", { name: "Load older messages" }));
    expect(await screen.findByText("older")).toBeInTheDocument();
    const texts = within(log).getAllByText(/older|newer/).map((el) => el.textContent);
    expect(texts).toEqual(["older", "newer"]);
    expect(calls.some((c) => c.path.includes("before=cur-x"))).toBe(true);
    expect(screen.queryByRole("button", { name: "Load older messages" })).not.toBeInTheDocument();
  });

  it("windows a long history", async () => {
    const many = Array.from({ length: VIRTUALIZE_AFTER + 5 }, (_, i) => message({ body: `msg ${i}` }));
    mockApi({ "GET /api/v1/channels/c1/messages": { items: many, next_cursor: null } });
    // jsdom lays nothing out; give the scroller a size so the virtualizer renders a window.
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(600);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(400);
    renderWithProviders(<MessageList channelId="c1" members={MEMBERS} canPost onOpenThread={vi.fn()} />);
    const log = await screen.findByRole("log", { name: "Messages" });
    await waitFor(() => expect(log.querySelectorAll("[data-index]").length).toBeGreaterThan(0));
    expect(log.querySelectorAll("article").length).toBeLessThan(many.length);
  });
});

describe("MessageItem (US-29)", () => {
  it("edits one's own message, keeping known mentions, and cancels", async () => {
    const { calls } = mockApi({
      "PATCH /api/v1/messages/mine": message({ id: "mine", body: "changed", author: { id: "u-me", full_name: "Me", is_member: true } }),
    });
    const mine = message({
      id: "mine",
      body: `hi <@${RIYA}> and <@${GONE}>`,
      mentions: [RIYA, GONE],
      author: { id: "u-me", full_name: "Me", is_member: true },
      edited_at: "2026-10-24T10:50:00Z",
    });
    const { user } = renderWithProviders(<MessageItem message={mine} members={MEMBERS} canPost />);
    expect(screen.getByText(/· edited/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reply in thread/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit" }));
    const box = screen.getByRole("combobox", { name: "Edit message" });
    expect(box).toHaveValue("hi @Riya Kapoor and @unknown member");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("combobox", { name: "Edit message" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("combobox", { name: "Edit message" })).not.toBeInTheDocument());
    expect(JSON.parse(String(calls.find((c) => c.method === "PATCH")!.body))).toEqual({
      body: `hi <@${RIYA}> and @unknown member`,
    });
  });

  it("deletes one's own message after confirming", async () => {
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    const { calls } = mockApi({ "DELETE /api/v1/messages/mine": [204, null] });
    const mine = message({ id: "mine", author: { id: "u-me", full_name: "Me", is_member: true } });
    const { user } = renderWithProviders(<MessageItem message={mine} members={MEMBERS} canPost />);
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(calls).toHaveLength(0);
    confirm.mockReturnValue(true);
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("labels requirement posts with and without a label, former members and deleted messages", () => {
    mockApi({});
    const onOpen = vi.fn();
    renderWithProviders(
      <>
        <MessageItem
          message={message({ kind: "requirement_post", payload: { label: "REQ-9" }, reply_count: 1 })}
          members={MEMBERS}
          canPost
          onOpenThread={onOpen}
        />
        <MessageItem
          message={message({ kind: "requirement_post", payload: null, reply_count: 2 })}
          members={MEMBERS}
          canPost
          onOpenThread={onOpen}
        />
        <MessageItem
          message={message({ author: { id: "g", full_name: "Gone", is_member: false }, deleted: true, edited_at: "x" })}
          members={MEMBERS}
          canPost
          onOpenThread={onOpen}
        />
      </>,
    );
    expect(screen.getByText(/REQ-9 · Requirement · Proposed/)).toBeInTheDocument();
    expect(screen.getAllByText(/Requirement · Proposed/)).toHaveLength(2);
    expect(screen.getByRole("button", { name: "1 reply" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "2 replies" })).toBeInTheDocument();
    expect(screen.getByText("(former member)")).toBeInTheDocument();
    expect(screen.getByText("This message was deleted.")).toBeInTheDocument();
    expect(screen.queryByText(/edited/)).not.toBeInTheDocument();
  });

  it("offers no edit on another's message, a deleted one, or without posting rights", () => {
    mockApi({});
    const own = { id: "u-me", full_name: "Me", is_member: true };
    renderWithProviders(
      <>
        <MessageItem message={message({ author: own, deleted: true })} members={MEMBERS} canPost />
        <MessageItem message={message({ author: own })} members={MEMBERS} canPost={false} />
        <MessageItem message={message({ author: own, kind: "requirement_post" })} members={MEMBERS} canPost />
        <MessageItem message={message({ author: null, kind: "system", body: "joined" })} members={MEMBERS} canPost />
        <MessageItem message={message({ author: null, kind: "analysis_card", body: "card text", payload: null })} members={MEMBERS} canPost />
      </>,
    );
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("article", { name: "Message from the app" })[0]).toHaveTextContent("RCD");
    expect(screen.getByRole("region", { name: "Analysis result" })).toHaveTextContent("card text");
  });
});

describe("Thread", () => {
  it("shows a failed thread with its root, without a reply box when read-only", async () => {
    mockApi({ "GET /api/v1/messages/root/thread": err(500, "down") });
    const root = message({ id: "root", body: "root body" });
    renderWithProviders(<Thread root={root} members={MEMBERS} canPost readOnly onClose={vi.fn()} />);
    expect(await screen.findByText("The thread could not be loaded.")).toBeInTheDocument();
    expect(screen.getByText("root body")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("offers no reply under a deleted root and posts a reply otherwise", async () => {
    const { calls } = mockApi({
      "GET /api/v1/messages/root/thread": [message({ id: "root" })],
      "POST /api/v1/channels/c1/messages": [201, message({ id: "rep", parent_id: "root", body: "ok" })],
    });
    const { user, rerender } = renderWithProviders(
      <Thread root={message({ id: "root", deleted: true })} members={MEMBERS} canPost readOnly={false} onClose={vi.fn()} />,
    );
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    rerender(<Thread root={message({ id: "root" })} members={MEMBERS} canPost readOnly={false} onClose={vi.fn()} />);
    await user.type(screen.getByRole("combobox", { name: "Reply in thread" }), "ok{Enter}");
    await waitFor(() =>
      expect(JSON.parse(String(calls.find((c) => c.method === "POST")!.body))).toEqual({ body: "ok", parent_id: "root" }),
    );
  });

  it("is closed without a root", () => {
    mockApi({});
    renderWithProviders(<Thread root={null} members={MEMBERS} canPost readOnly={false} onClose={vi.fn()} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Composer (US-29)", () => {
  it("navigates suggestions with the arrows, picks with Tab and the mouse, and closes with Escape", async () => {
    const onSend = vi.fn(async () => undefined);
    const { user } = renderWithProviders(<Composer label="Msg" members={MEMBERS} onSend={onSend} />);
    const box = screen.getByRole("combobox", { name: "Msg" });
    await user.type(box, "@");
    expect(screen.getAllByRole("option")).toHaveLength(3);
    await user.keyboard("{ArrowUp}");
    expect(screen.getAllByRole("option")[2]).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowDown}");
    expect(screen.getAllByRole("option")[0]).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowDown}{Tab}");
    expect(box).toHaveValue("@Riya Kapoor ");

    await user.type(box, "@ar");
    fireEvent.mouseDown(screen.getByRole("option", { name: /Arjun Mehta/ }));
    expect(box).toHaveValue("@Riya Kapoor @Arjun Mehta ");

    await user.type(box, "@");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    await user.keyboard("{Shift>}{Enter}{/Shift}");
    expect(onSend).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(onSend).toHaveBeenCalledWith(`<@${RIYA}> <@u-arjun> @`);
  });

  it("does not pick the same member twice", async () => {
    const onSend = vi.fn(async () => undefined);
    const { user } = renderWithProviders(<Composer label="Msg" members={MEMBERS} onSend={onSend} />);
    const box = screen.getByRole("combobox", { name: "Msg" });
    await user.type(box, "@Riy{Enter}@Riy{Enter}{Enter}");
    expect(onSend).toHaveBeenCalledWith(`<@${RIYA}> <@${RIYA}>`);
  });

  it("does not send blank text, cancels with Escape, and shows send failures", async () => {
    const onCancel = vi.fn();
    const onSend = vi
      .fn<(body: string) => Promise<unknown>>()
      .mockRejectedValueOnce(new ApiError(403, "x", "Channel archived"))
      .mockRejectedValueOnce(new Error("boom"));
    const { user } = renderWithProviders(
      <Composer label="Msg" members={[]} onSend={onSend} onCancel={onCancel} initial="  " />,
    );
    const box = screen.getByRole("combobox", { name: "Msg" });
    await user.click(box);
    await user.keyboard("{Enter}");
    expect(onSend).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledOnce();

    await user.type(box, "hi{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Channel archived");
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("The message could not be sent.");
    expect(box).toHaveValue("  hi");
  });

  it("ignores Escape without a cancel handler and a second send while one is in flight", async () => {
    let release: () => void = () => undefined;
    const onSend = vi.fn(() => new Promise<void>((resolve) => (release = resolve)));
    const { user } = renderWithProviders(<Composer label="Msg" members={[]} onSend={onSend} initial="x" />);
    const box = screen.getByRole("combobox", { name: "Msg" });
    await user.click(box);
    await user.keyboard("{Escape}{Enter}{Enter}");
    expect(onSend).toHaveBeenCalledTimes(1);
    release();
    await waitFor(() => expect(box).toHaveValue(""));
  });
});

const run = (overrides: Partial<AnalysisRun> = {}): AnalysisRun => ({
  id: "run-1",
  project_id: "p1",
  scope: "requirement",
  subject_id: "r31",
  status: "done",
  pairs_total: 1,
  pairs_failed: 0,
  checks_total: 1,
  checks_failed: 0,
  error_message: null,
  created_at: "2026-11-21T10:42:00Z",
  finished_at: "2026-11-21T10:42:14Z",
  findings: [],
  ...overrides,
});
const finding = (overrides: Record<string, unknown>) =>
  ({
    id: "f1",
    category: "Duplicate",
    severity: null,
    confidence_percent: 55,
    low_confidence: true,
    explanation: "Same thing twice.",
    requirements: [{ id: "r31", label: "REQ-031" }],
    clarification: { question: "Keep which?", answered: true },
    ...overrides,
  }) as unknown as AnalysisRun["findings"][number];
const card = (payload: Record<string, unknown> | null, extra: Partial<Message> = {}) =>
  message({ id: "card", kind: "analysis_card", body: "Plain fallback", author: null, payload, ...extra });

describe("ResultCard (US-31)", () => {
  const ROUTE = { route: "/w/w1/p/p1/channels/c1", path: "/w/:workspaceId/p/:projectId/channels/:channelId" };

  it("falls back to the plain text without a run, and has no map link without a requirement", () => {
    mockApi({});
    renderWithProviders(<ResultCard message={card({ run_id: 7, requirement_id: 3 })} />, ROUTE);
    expect(screen.getByText("Plain fallback")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View on map" })).not.toBeInTheDocument();
  });

  it("works outside a project route", () => {
    mockApi({});
    renderWithProviders(<ResultCard message={card(null)} />);
    expect(screen.getByText("Plain fallback")).toBeInTheDocument();
  });

  it("shows a running analysis, a low-confidence finding on the subject alone and failed comparisons", async () => {
    mockApi({
      "GET /api/v1/analysis-runs/run-1": run({
        status: "running",
        pairs_failed: 1,
        error_message: "LLM unavailable",
        findings: [finding({})],
      }),
    });
    renderWithProviders(
      <ResultCard message={card({ run_id: "run-1", requirement_id: "r31" }, { edited_at: "2026-11-21T10:43:00Z" })} />,
      ROUTE,
    );
    expect(await screen.findByText("Analysing…")).toBeInTheDocument();
    expect(screen.getByText("Duplicate")).toBeInTheDocument();
    expect(screen.getByText(/low confidence — recommend manual review/)).toBeInTheDocument();
    expect(screen.getByText("(answered)")).toBeInTheDocument();
    expect(screen.getByText(/1 comparison could not be completed/)).toBeInTheDocument();
    expect(screen.getByText("Analysis could not finish: LLM unavailable")).toBeInTheDocument();
  });

  it("names unlabelled other requirements, counts several failures and omits a duration it lacks", async () => {
    mockApi({
      "GET /api/v1/analysis-runs/run-1": run({
        finished_at: null,
        pairs_failed: 1,
        checks_failed: 1,
        findings: [
          finding({
            low_confidence: false,
            severity: "low",
            clarification: { question: "Q?", answered: false },
            requirements: [{ id: "r31", label: "REQ-031" }, { id: "r2", label: null }],
          }),
          finding({ id: "f2", clarification: null }),
        ],
      }),
    });
    const { container } = renderWithProviders(
      <ResultCard message={card({ run_id: "run-1", requirement_id: "r31" })} />,
      ROUTE,
    );
    expect(await screen.findByText("Duplicate with —")).toBeInTheDocument();
    expect(screen.getByText("low")).toBeInTheDocument();
    expect(screen.queryByText(/ s$/)).not.toBeInTheDocument();
    expect(screen.getByText(/2 comparisons could not be completed/)).toBeInTheDocument();
    expect(container.querySelectorAll(".result-question")).toHaveLength(1);
  });

  it("offers no concern on a clean result to someone who cannot open issues", async () => {
    mockApi({ "GET /api/v1/analysis-runs/run-1": run({}), ...perms([]) });
    renderWithProviders(<ResultCard message={card({ run_id: "run-1" })} />, ROUTE);
    expect(await screen.findByText(/No issues detected by analysis/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Raise a concern" })).not.toBeInTheDocument();
  });

  it("raises a concern without a requirement and closes the dialog", async () => {
    mockApi({ "GET /api/v1/analysis-runs/run-1": run({}), ...perms(["issue.open"]) });
    const { user } = renderWithProviders(<ResultCard message={card({ run_id: "run-1" })} />, ROUTE);
    await user.click(await screen.findByRole("button", { name: "Raise a concern" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

describe("upsertMessage", () => {
  it("adds a new top-level message to the newest page only, and updates an existing one", () => {
    const client = new QueryClient();
    const first = message({ id: "a" });
    client.setQueryData<InfiniteData<MessagePage>>(["messages", "c1"], {
      pages: [
        { items: [first], next_cursor: "x" },
        { items: [message({ id: "old" })], next_cursor: null },
      ],
      pageParams: [null, "x"],
    });
    upsertMessage(client, message({ id: "b" }));
    upsertMessage(client, { ...first, body: "edited" });
    const data = client.getQueryData<InfiniteData<MessagePage>>(["messages", "c1"])!;
    expect(data.pages[0].items.map((m) => [m.id, m.body])).toEqual([
      ["a", "edited"],
      ["b", "hello"],
    ]);
    expect(data.pages[1].items.map((m) => m.id)).toEqual(["old"]);
  });

  it("leaves an unloaded history alone and refreshes reply counts for a reply", () => {
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    upsertMessage(client, message({ id: "x" }));
    expect(client.getQueryData(["messages", "c1"])).toBeUndefined();

    client.setQueryData<Message[]>(["thread", "root"], [message({ id: "root" })]);
    const reply = message({ id: "r", parent_id: "root" });
    upsertMessage(client, reply);
    upsertMessage(client, { ...reply, body: "changed" });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["messages", "c1"] });
    expect(client.getQueryData<Message[]>(["thread", "root"])!.map((m) => [m.id, m.body])).toEqual([
      ["root", "hello"],
      ["r", "changed"],
    ]);
  });
});

describe("useMarkRead", () => {
  it("clears the unread count in the channel list once read", async () => {
    const { queryClient } = (() => {
      mockApi(viewRoutes([]));
      return renderWithProviders(<ChannelView />, VIEW);
    })();
    queryClient.setQueryData(["channels", "p1"], [{ ...CHANNEL, unread_count: 4 }, { ...CHANNEL, id: "c2", unread_count: 2 }]);
    await waitFor(() =>
      expect(queryClient.getQueryData<{ id: string; unread_count: number }[]>(["channels", "p1"])).toEqual([
        expect.objectContaining({ id: "c1", unread_count: 0 }),
        expect.objectContaining({ id: "c2", unread_count: 2 }),
      ]),
    );
  });
});
