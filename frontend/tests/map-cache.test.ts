import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import type { RealtimeEvent } from "../src/api/types";
import { applyEvent } from "../src/app/socket";

const delta: RealtimeEvent = {
  type: "graph.delta",
  workspace_id: "w1",
  project_id: "p1",
  channel_id: null,
  entity_id: null,
  at: "2026-12-11T09:00:00Z",
  data: {},
};

describe("graph.delta and the cached map (review B19)", () => {
  it("invalidates a snapshot no map is showing, so returning to the map re-reads it", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["graph", "p1"], { revision: 4 });

    applyEvent(queryClient, delta);

    expect(queryClient.getQueryState(["graph", "p1"])?.isInvalidated).toBe(true);
  });

  it("leaves an open map's snapshot to its own delta handler", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(["graph", "p1"], { revision: 4 });
    const observer = new QueryObserver(queryClient, { queryKey: ["graph", "p1"], staleTime: Infinity, enabled: false });
    const unsubscribe = observer.subscribe(() => undefined);

    applyEvent(queryClient, delta);

    expect(queryClient.getQueryState(["graph", "p1"])?.isInvalidated).toBe(false);
    unsubscribe();
  });
});
