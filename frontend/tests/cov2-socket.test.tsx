// Coverage for the realtime connection, the event-to-cache map and the provider hooks
// (US-03, US-13, US-14, US-29, US-52, US-53; docs/contracts/realtime.md).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook } from "@testing-library/react";
import { setAccessToken, setUnauthorizedHandler } from "../src/api/client";
import type { RealtimeEvent } from "../src/api/types";
import {
  RealtimeConnection,
  RealtimeProvider,
  applyEvent,
  useChannelRealtime,
  useProjectRealtime,
  useRealtimeEvents,
  type SocketFactory,
} from "../src/app/socket";

type Socket = ReturnType<SocketFactory>;

class FakeSocket {
  static all: FakeSocket[] = [];
  readyState = 0;
  sent: unknown[] = [];
  closed = false;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.all.push(this);
  }
  send(data: string) {
    this.sent.push(JSON.parse(data));
  }
  close() {
    this.closed = true;
    this.readyState = 3;
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  raw(data: string) {
    this.onmessage?.({ data });
  }
  receive(frame: unknown) {
    this.raw(JSON.stringify(frame));
  }
  drop(code = 1006) {
    this.readyState = 3;
    this.onclose?.({ code });
  }
}

const factory: SocketFactory = (url) => new FakeSocket(url) as unknown as Socket;
const connection = () => new RealtimeConnection("ws://test/ws", factory);
const last = () => FakeSocket.all[FakeSocket.all.length - 1];

function event(type: string, extra: Partial<RealtimeEvent> = {}): RealtimeEvent {
  return {
    type,
    workspace_id: "w",
    project_id: "p",
    channel_id: null,
    entity_id: "e",
    at: "2026-11-01T00:00:00Z",
    data: {},
    ...extra,
  };
}

function keysAfter(ev: RealtimeEvent): unknown[] {
  const client = new QueryClient();
  const spy = vi.spyOn(client, "invalidateQueries");
  applyEvent(client, ev);
  return spy.mock.calls.map(([filters]) => (filters ? filters.queryKey : "all"));
}

beforeEach(() => {
  FakeSocket.all = [];
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  setAccessToken(null);
  setUnauthorizedHandler(null);
});

describe("RealtimeConnection lifecycle", () => {
  beforeEach(() => vi.useFakeTimers());

  it("opens a real WebSocket by default", () => {
    const created: string[] = [];
    class StubWebSocket extends FakeSocket {
      constructor(url: string) {
        super(url);
        created.push(url);
      }
    }
    vi.stubGlobal("WebSocket", StubWebSocket);
    const realtime = new RealtimeConnection("ws://default/ws");
    realtime.connect("jwt");
    expect(created).toEqual(["ws://default/ws"]);
  });

  it("closes the socket on disconnect and does not reconnect", () => {
    const realtime = connection();
    realtime.connect("jwt");
    const socket = last();
    socket.open();
    socket.receive({ type: "ready" });
    realtime.disconnect();
    expect(socket.closed).toBe(true);
    socket.drop();
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.all).toHaveLength(1);
    realtime.disconnect(); // nothing open: a no-op
  });

  it("does not open a socket without a token", () => {
    connection().connect("");
    expect(FakeSocket.all).toHaveLength(0);
  });

  it("replaces the socket on a second connect and ignores the old one closing", () => {
    const realtime = connection();
    realtime.connect("a");
    const first = last();
    realtime.connect("b");
    expect(first.closed).toBe(true);
    expect(FakeSocket.all).toHaveLength(2);
    first.drop();
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.all).toHaveLength(2);
  });

  it("uses the client's fresher token when apiFetch refreshed it", () => {
    setAccessToken("fresher");
    connection().connect("old");
    last().open();
    expect(last().sent[0]).toEqual({ type: "auth", token: "fresher" });
  });

  it("ignores frames that are not JSON or are unknown", () => {
    const realtime = connection();
    const handler = vi.fn();
    realtime.onEvent(handler);
    realtime.connect("jwt");
    last().open();
    last().raw("not json");
    last().receive({ type: "event" });
    last().receive({ type: "pong" });
    expect(handler).not.toHaveBeenCalled();
  });

  it("pings while connected, and restarts the ping on a second ready", () => {
    const realtime = connection();
    realtime.connect("jwt");
    const socket = last();
    socket.open();
    socket.receive({ type: "ready" });
    socket.receive({ type: "ready" });
    vi.advanceTimersByTime(25_000);
    expect(socket.sent.filter((f) => (f as { type: string }).type === "ping")).toHaveLength(1);
    socket.readyState = 0;
    vi.advanceTimersByTime(25_000);
    expect(socket.sent.filter((f) => (f as { type: string }).type === "ping")).toHaveLength(1);
  });

  it("stops retrying after five failed attempts", () => {
    const realtime = connection();
    realtime.connect("jwt");
    for (let attempt = 0; attempt < 6; attempt += 1) {
      last().drop();
      vi.advanceTimersByTime(30_000);
    }
    expect(FakeSocket.all).toHaveLength(6);
  });

  it("tells revoked handlers when the membership is revoked, until they stop listening", () => {
    const realtime = connection();
    const revoked = vi.fn();
    const stop = realtime.onRevoked(revoked);
    realtime.connect("jwt");
    last().drop(4403);
    expect(revoked).toHaveBeenCalledOnce();
    stop();
    realtime.connect("jwt");
    last().drop(4403);
    expect(revoked).toHaveBeenCalledOnce();
  });

  it("counts project watchers and unsubscribes only when the last one stops", () => {
    const realtime = connection();
    realtime.connect("jwt");
    const socket = last();
    socket.open();
    socket.receive({ type: "ready" });
    const stopA = realtime.watchProject("p");
    const stopB = realtime.watchProject("p");
    stopA();
    expect(socket.sent).not.toContainEqual({ type: "unsubscribe", project_id: "p" });
    stopB();
    expect(socket.sent).toContainEqual({ type: "unsubscribe", project_id: "p" });
    stopB(); // a second stop for a gone entry still just unsubscribes
    expect(socket.sent.filter((f) => (f as { type: string }).type === "unsubscribe")).toHaveLength(2);
  });

  it("counts channel watchers the same way", () => {
    const realtime = connection();
    realtime.connect("jwt");
    const socket = last();
    socket.open();
    socket.receive({ type: "ready" });
    const stopA = realtime.watchChannel("c");
    const stopB = realtime.watchChannel("c");
    stopA();
    expect(socket.sent).not.toContainEqual({ type: "unsubscribe", channel_id: "c" });
    stopB();
    expect(socket.sent).toContainEqual({ type: "unsubscribe", channel_id: "c" });
    stopB();
    expect(socket.sent.filter((f) => (f as { type: string }).type === "unsubscribe")).toHaveLength(2);
  });

  it("does not reconnect after a refresh when the session ended meanwhile", async () => {
    vi.useRealTimers();
    let release: (value: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>((resolve) => (release = resolve))),
    );
    const signedOut = vi.fn();
    setUnauthorizedHandler(signedOut);
    const realtime = connection();
    realtime.connect("stale");
    last().drop(4401);
    realtime.disconnect();
    release(new Response(JSON.stringify({ access_token: "fresh" })));
    await vi.waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(FakeSocket.all).toHaveLength(1);
    expect(signedOut).not.toHaveBeenCalled();
  });
});

describe("applyEvent", () => {
  it("re-reads findings and the run when an analysis completes", () => {
    expect(keysAfter(event("analysis.completed"))).toEqual(
      expect.arrayContaining([
        ["findings", "p"],
        ["analysis-run", "e"],
        ["analytics", "p"],
        ["workspace-analytics", "w"],
      ]),
    );
    expect(keysAfter(event("analysis.completed", { entity_id: null }))).not.toContainEqual([
      "analysis-run",
      null,
    ]);
  });

  it("re-reads only documents for an unfinished extraction", () => {
    expect(keysAfter(event("analysis.progress", { data: { status: "running" } }))).toEqual([
      ["documents", "p"],
    ]);
  });

  it("re-reads the channel list and, with an id, the channel", () => {
    expect(keysAfter(event("channel.updated", { channel_id: "c" }))).toEqual([
      ["channels", "p"],
      ["channel", "c"],
    ]);
    expect(keysAfter(event("channel.created"))).toEqual([["channels", "p"]]);
  });

  it("re-reads issues, the issue and a new comment's discussion", () => {
    expect(keysAfter(event("issue.commented"))).toEqual(
      expect.arrayContaining([
        ["issues", "p"],
        ["issue", "e"],
        ["issue-comments", "e"],
      ]),
    );
    const updated = keysAfter(event("issue.updated"));
    expect(updated).toContainEqual(["issue", "e"]);
    expect(updated).not.toContainEqual(["issue-comments", "e"]);
    expect(keysAfter(event("issue.created", { entity_id: null }))).not.toContainEqual([
      "issue",
      null,
    ]);
  });

  it("re-reads change requests, and a merge's requirement, history and issues", () => {
    const merged = keysAfter(event("change_request.merged", { data: { requirement_id: "r" } }));
    expect(merged).toEqual(
      expect.arrayContaining([
        ["change-requests", "p"],
        ["change-request", "e"],
        ["requirement", "r"],
        ["versions", "r"],
        ["requirements", "p"],
        ["issues", "p"],
      ]),
    );
    const noRequirement = keysAfter(event("change_request.merged", { entity_id: null }));
    expect(noRequirement).not.toContainEqual(["versions", "r"]);
    expect(noRequirement).not.toContainEqual(["change-request", null]);
  });

  it("re-reads the decision for an opened or updated change request", () => {
    expect(keysAfter(event("change_request.opened"))).toContainEqual([
      "decision",
      "change-requests",
      "e",
    ]);
    expect(keysAfter(event("change_request.updated"))).toContainEqual([
      "decision",
      "change-requests",
      "e",
    ]);
  });

  it("re-reads baselines, SRS documents and members", () => {
    expect(keysAfter(event("baseline.created"))).toEqual([["baselines", "p"]]);
    expect(keysAfter(event("srs.updated"))).toEqual([
      ["srs-list", "p"],
      ["srs", "e"],
    ]);
    expect(keysAfter(event("srs.created", { entity_id: null }))).toEqual([["srs-list", "p"]]);
    expect(keysAfter(event("membership.revoked", { project_id: null }))).toEqual([
      ["members", "w"],
    ]);
  });

  it("re-reads a requirement's discussion, and its comments for a comment", () => {
    expect(keysAfter(event("requirement.activity", { data: { what: "comment" } }))).toEqual([
      ["social", "e"],
      ["comments", "e"],
    ]);
    expect(keysAfter(event("requirement.activity", { data: { what: "vote" } }))).toEqual([
      ["social", "e"],
    ]);
  });

  it("re-reads notifications and a ready suggestion", () => {
    expect(keysAfter(event("notification.created", { project_id: null }))).toEqual([
      ["notifications"],
      ["notification-counts"],
    ]);
    expect(
      keysAfter(event("suggestion.ready", { project_id: null, data: { finding_id: "f" } })),
    ).toEqual([["suggestion", "f"]]);
    expect(keysAfter(event("suggestion.ready", { project_id: null }))).toEqual([]);
  });

  it("ignores project events without a project", () => {
    expect(keysAfter(event("analysis.completed", { project_id: null }))).toEqual([]);
    expect(keysAfter(event("issue.created", { project_id: null }))).toEqual([]);
  });
});

describe("RealtimeProvider and hooks", () => {
  function setup(token: string | null) {
    const realtime = connection();
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>
        <RealtimeProvider token={token} connection={realtime}>
          {children}
        </RealtimeProvider>
      </QueryClientProvider>
    );
    return { realtime, client, spy, wrapper };
  }

  it("connects with the token, applies events, re-syncs and handles a revoke", () => {
    const { spy, wrapper } = setup("jwt");
    const { unmount } = render(<p>child</p>, { wrapper });
    const socket = last();
    socket.open();
    expect(socket.sent[0]).toEqual({ type: "auth", token: "jwt" });

    socket.receive({ type: "ready" });
    expect(spy).toHaveBeenCalledWith();
    socket.receive({ type: "event", event: event("baseline.created") });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["baselines", "p"] });

    socket.drop(4403);
    expect(spy).toHaveBeenCalledWith({ queryKey: ["workspaces"] });
    expect(spy).toHaveBeenCalledWith({ queryKey: ["permissions"] });

    unmount();
  });

  it("disconnects on unmount", () => {
    const { wrapper } = setup("jwt");
    const { unmount } = render(<p>child</p>, { wrapper });
    const socket = last();
    unmount();
    expect(socket.closed).toBe(true);
  });

  it("stays offline without a token and builds its own connection", () => {
    const client = new QueryClient();
    render(
      <QueryClientProvider client={client}>
        <RealtimeProvider token={null}>
          <p>child</p>
        </RealtimeProvider>
      </QueryClientProvider>,
    );
    expect(FakeSocket.all).toHaveLength(0);
  });

  it("watches a project and a channel while mounted", () => {
    const { realtime, wrapper } = setup("jwt");
    const project = vi.spyOn(realtime, "watchProject");
    const channel = vi.spyOn(realtime, "watchChannel");
    const { unmount } = renderHook(
      () => {
        useProjectRealtime("p");
        useChannelRealtime("c");
        useProjectRealtime(undefined);
        useChannelRealtime(undefined);
      },
      { wrapper },
    );
    expect(project).toHaveBeenCalledWith("p");
    expect(channel).toHaveBeenCalledWith("c");
    expect(project).toHaveBeenCalledTimes(1);
    unmount();
  });

  it("does nothing outside a provider", () => {
    const handler = vi.fn();
    const { unmount } = renderHook(() => {
      useProjectRealtime("p");
      useChannelRealtime("c");
      useRealtimeEvents(handler);
    });
    unmount();
    expect(handler).not.toHaveBeenCalled();
  });

  it("passes events to the latest handler and stops on unmount", () => {
    const { realtime, wrapper } = setup("jwt");
    const first = vi.fn();
    const second = vi.fn();
    const { rerender, unmount } = renderHook(({ h }) => useRealtimeEvents(h), {
      wrapper,
      initialProps: { h: first },
    });
    rerender({ h: second });
    last().open();
    last().receive({ type: "event", event: event("srs.created") });
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledOnce();
    const stop = vi.spyOn(realtime, "disconnect");
    unmount();
    expect(stop).toHaveBeenCalled();
  });
});
