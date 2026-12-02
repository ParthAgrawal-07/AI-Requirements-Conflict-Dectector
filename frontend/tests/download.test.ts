import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getAccessToken, setAccessToken, setUnauthorizedHandler } from "../src/api/client";
import { apiDownload } from "../src/api/download";

// Exports (US-41, US-18) download through fetch because the bearer token lives in memory only.
type Answer = { status: number; body?: string; auth?: string | null; credentials?: string };

function stubFetch(answers: Record<string, number[]>) {
  const seen: Answer[] = [];
  const queues = new Map(Object.entries(answers).map(([path, codes]) => [path, [...codes]]));
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input)).pathname;
    const status = queues.get(path)?.shift() ?? 404;
    const headers = new Headers(init?.headers);
    seen.push({ status, auth: headers.get("Authorization"), credentials: init?.credentials });
    if (path.endsWith("/auth/refresh")) {
      return status === 200
        ? new Response(JSON.stringify({ access_token: "fresh", token_type: "bearer", expires_in: 900 }))
        : new Response(JSON.stringify({ error: { code: "session_expired", message: "x" } }), { status });
    }
    if (status !== 200) {
      return new Response(JSON.stringify({ error: { code: "x", message: "Not allowed" } }), { status });
    }
    return new Response("a,b\n1,2\n", { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return seen;
}

const EXPORT = "/api/v1/projects/p1/audit/export";

let saved: string[] = [];

beforeEach(() => {
  // jsdom has no object URLs and cannot follow a download link: record what would be saved.
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  saved = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(this.download);
  });
});

afterEach(() => {
  setAccessToken(null);
  setUnauthorizedHandler(null);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("apiDownload", () => {
  it("sends the in-memory bearer token", async () => {
    setAccessToken("jwt");
    const seen = stubFetch({ [EXPORT]: [200] });
    await apiDownload("/projects/p1/audit/export", "trail.csv");
    expect(seen).toEqual([{ status: 200, auth: "Bearer jwt", credentials: undefined }]);
    expect(saved).toEqual(["trail.csv"]);
  });

  it("refreshes an expired token once and retries", async () => {
    setAccessToken("stale");
    const seen = stubFetch({ [EXPORT]: [401, 200], "/api/v1/auth/refresh": [200] });
    await apiDownload("/projects/p1/audit/export", "trail.csv");
    expect(seen.map((s) => [s.status, s.auth])).toEqual([
      [401, "Bearer stale"],
      [200, null],
      [200, "Bearer fresh"],
    ]);
    expect(seen[1].credentials).toBe("include"); // the refresh cookie travels only to /auth
    expect(getAccessToken()).toBe("fresh");
  });

  it("ends the session when the refresh fails too", async () => {
    setAccessToken("stale");
    const signedOut = vi.fn();
    setUnauthorizedHandler(signedOut);
    stubFetch({ [EXPORT]: [401], "/api/v1/auth/refresh": [401] });
    await expect(apiDownload("/projects/p1/audit/export", "trail.csv")).rejects.toMatchObject({
      status: 401,
    });
    expect(signedOut).toHaveBeenCalledTimes(1);
  });

  it("does not try to refresh a forbidden export", async () => {
    setAccessToken("jwt");
    const seen = stubFetch({ [EXPORT]: [403] });
    await expect(apiDownload("/projects/p1/audit/export", "trail.csv")).rejects.toMatchObject({
      status: 403,
      message: "Not allowed",
    });
    expect(seen).toHaveLength(1);
    expect(saved).toEqual([]);
  });
});
