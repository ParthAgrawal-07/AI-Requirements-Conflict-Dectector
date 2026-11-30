// Coverage for the app core: the HTTP client, sign-in state, guarded routes, the app shell,
// permissions and the shared components (US-19, US-24, US-27, US-56).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Route, Routes, useLocation } from "react-router-dom";
import { render, renderHook } from "@testing-library/react";
import {
  ApiError,
  apiDownload,
  apiFetch,
  setAccessToken,
  setUnauthorizedHandler,
  triggerUnauthorized,
} from "../src/api/client";
import { AppShell } from "../src/app/AppShell";
import { useAuth } from "../src/app/auth";
import { RequireAuth, RootRedirect } from "../src/app/routes";
import { usePermissions } from "../src/app/usePermissions";
import { Drawer } from "../src/components/Drawer";
import { SourceBadge } from "../src/components/SourceBadge";
import { useToast } from "../src/components/Toast";
import { LoginPage } from "../src/features/auth/LoginPage";
import { SignupWithCodePage } from "../src/features/auth/SignupWithCodePage";
import { FindingsPrototype } from "../src/features/prototypes/FindingsPrototype";
import { mockApi, renderWithProviders, screen, waitFor, within } from "./test-utils";

const ME = {
  id: "u1",
  email: "parth@acme.in",
  full_name: "Parth Agrawal",
  platform_role: null,
  is_active: true,
  created_at: "2026-10-01T00:00:00Z",
  memberships: [],
};
const TOKEN = { access_token: "jwt", token_type: "bearer", expires_in: 3600 };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  setAccessToken(null);
  setUnauthorizedHandler(null);
  localStorage.clear();
});

describe("apiFetch edge cases", () => {
  it("falls back to the status text, then a generic message, for a body that is not JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("<html>", { status: 502, statusText: "Bad Gateway" })),
    );
    await expect(apiFetch("/x")).rejects.toMatchObject({ code: "http_error", message: "Bad Gateway" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 500 })));
    await expect(apiFetch("/x")).rejects.toMatchObject({ message: "Request failed" });
  });

  it("re-raises an aborted request as it is", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new DOMException("aborted", "AbortError");
      }),
    );
    await expect(apiFetch("/x")).rejects.toMatchObject({ name: "AbortError" });
  });

  it("reports any other DOMException as a network error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new DOMException("nope", "NetworkError");
      }),
    );
    await expect(apiFetch("/x")).rejects.toMatchObject({ code: "network_error" });
  });

  it("retries with a token another call refreshed meanwhile, without refreshing again", async () => {
    setAccessToken("old");
    const seen: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        seen.push(`${url} ${(init.headers as Record<string, string>).Authorization ?? ""}`);
        if (seen.length === 1) {
          setAccessToken("new");
          return new Response(null, { status: 401 });
        }
        return new Response(JSON.stringify({ ok: true }), { status: 200 });
      }),
    );
    await expect(apiFetch("/x")).resolves.toEqual({ ok: true });
    expect(seen).toHaveLength(2);
    expect(seen[1]).toContain("Bearer new");
  });
});

describe("apiDownload (client)", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() }),
    );
  });
  afterEach(() => vi.useRealTimers());

  it("saves the file through a temporary link and frees it later", async () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    vi.stubGlobal("fetch", vi.fn(async () => new Response("csv", { status: 200 })));
    await apiDownload("/audit", "audit.csv", { format: "csv" });
    expect(click).toHaveBeenCalledOnce();
    expect(document.querySelector("a[download]")).toBeNull();
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1000);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:x");
  });

  it("refreshes an expired token and retries", async () => {
    setAccessToken("old");
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh")) {
        return new Response(JSON.stringify({ access_token: "fresh" }), { status: 200 });
      }
      return fetchMock.mock.calls.length === 1
        ? new Response(null, { status: 401 })
        : new Response("ok", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    await apiDownload("/audit", "a.csv");
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("uses a token refreshed meanwhile", async () => {
    setAccessToken("old");
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const fetchMock = vi.fn(async () => {
      if (fetchMock.mock.calls.length === 1) {
        setAccessToken("new");
        return new Response(null, { status: 401 });
      }
      return new Response("ok", { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    await apiDownload("/audit", "a.csv");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("ends the session and raises when the refresh fails too", async () => {
    setAccessToken("old");
    const signedOut = vi.fn();
    setUnauthorizedHandler(signedOut);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ error: { code: "unauthorized", message: "No" } }), {
          status: 401,
        }),
      ),
    );
    await expect(apiDownload("/audit", "a.csv")).rejects.toMatchObject({ status: 401 });
    expect(signedOut).toHaveBeenCalledOnce();
  });

  it("raises without refreshing when signed out", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiDownload("/audit", "a.csv")).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("raises when the refresh comes back but the retry is refused", async () => {
    setAccessToken("old");
    const signedOut = vi.fn();
    setUnauthorizedHandler(signedOut);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/auth/refresh")
          ? new Response(JSON.stringify({ access_token: "fresh" }), { status: 200 })
          : new Response(null, { status: 401 }),
      ),
    );
    await expect(apiDownload("/audit", "a.csv")).rejects.toMatchObject({ status: 401 });
    expect(signedOut).toHaveBeenCalledOnce();
  });
});

function AuthProbe() {
  const { user, expired, refreshUser, login } = useAuth();
  return (
    <div>
      <p>user: {user?.full_name ?? "none"}</p>
      <p>expired: {String(expired)}</p>
      <button type="button" onClick={() => void refreshUser()}>
        refresh user
      </button>
      <button type="button" onClick={() => void login("a@b.c", "pw").catch(() => undefined)}>
        sign in
      </button>
    </div>
  );
}

describe("AuthProvider", () => {
  it("clears the token when the profile cannot be read after sign-in", async () => {
    mockApi({
      "POST /api/v1/auth/login": TOKEN,
      "GET /api/v1/auth/me": [500, { error: { code: "boom", message: "Boom" } }],
    });
    const { user } = renderWithProviders(<AuthProbe />);
    await user.click(screen.getByRole("button", { name: "sign in" }));
    await waitFor(() => expect(screen.getByText("user: none")).toBeInTheDocument());
    const { getAccessToken } = await import("../src/api/client");
    expect(getAccessToken()).toBeNull();
  });

  it("marks the session expired when the server refuses the token, and re-reads the user", async () => {
    mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "POST /api/v1/auth/logout": [204, null],
    });
    const { user } = renderWithProviders(<AuthProbe />, { restoreSession: true });
    expect(await screen.findByText("user: Parth Agrawal")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "refresh user" }));
    triggerUnauthorized();
    expect(await screen.findByText("expired: true")).toBeInTheDocument();
    expect(screen.getByText("user: none")).toBeInTheDocument();
  });

  it("refuses to be used outside the provider", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => renderHook(() => useAuth())).toThrow("useAuth must be used inside <AuthProvider>");
  });
});

function Where() {
  const location = useLocation();
  return <p>at {location.pathname}</p>;
}

describe("RequireAuth and RootRedirect", () => {
  function renderRoot() {
    return renderWithProviders(
      <Routes>
        <Route
          path="/"
          element={
            <RequireAuth>
              <RootRedirect />
            </RequireAuth>
          }
        />
        <Route path="*" element={<Where />} />
      </Routes>,
      { route: "/", restoreSession: true },
    );
  }

  it("waits for the profile once a token is back", async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/auth/refresh")) return new Response(JSON.stringify(TOKEN));
        if (url.endsWith("/auth/me")) return new Promise<Response>((r) => (release = r));
        return new Response(JSON.stringify([]));
      }),
    );
    renderRoot();
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(2));
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    release(new Response(JSON.stringify(ME)));
    expect(await screen.findByText("You are not in a workspace yet")).toBeInTheDocument();
  });

  it("waits again while a signed-in user signs in anew", async () => {
    let release: (r: Response) => void = () => undefined;
    let meCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/auth/refresh") || url.endsWith("/auth/login")) {
          return new Response(JSON.stringify(TOKEN));
        }
        meCalls += 1;
        if (meCalls === 1) return new Response(JSON.stringify(ME));
        return new Promise<Response>((r) => (release = r));
      }),
    );
    const { user } = renderWithProviders(
      <RequireAuth>
        <AuthProbe />
      </RequireAuth>,
      { restoreSession: true },
    );
    await user.click(await screen.findByRole("button", { name: "sign in" }));
    expect(await screen.findByText("Loading…")).toBeInTheDocument();
    release(new Response(JSON.stringify(ME)));
    expect(await screen.findByText("user: Parth Agrawal")).toBeInTheDocument();
  });

  it("shows a failed workspace list with a retry", async () => {
    const { fetchMock } = mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "GET /api/v1/workspaces": [500, { error: { code: "boom", message: "Workspaces are down" } }],
    });
    const { user } = renderRoot();
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Workspaces are down")).toBeInTheDocument();
    const before = fetchMock.mock.calls.length;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(before));
  });

  it("opens the last project when it still exists", async () => {
    localStorage.setItem("rcd.lastProject", JSON.stringify({ workspaceId: "w1", projectId: "p1" }));
    mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "GET /api/v1/workspaces": [{ id: "w1", name: "IT314", role: "Owner" }],
      "GET /api/v1/workspaces/w1/projects": { items: [{ id: "p1", name: "RCD" }], total: 1 },
    });
    renderRoot();
    expect(await screen.findByText("at /w/w1/p/p1")).toBeInTheDocument();
  });

  it("opens the last workspace when its project is gone or was never chosen", async () => {
    localStorage.setItem("rcd.lastProject", JSON.stringify({ workspaceId: "w1", projectId: "gone" }));
    mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "GET /api/v1/workspaces": [{ id: "w1", name: "IT314", role: "Owner" }],
      "GET /api/v1/workspaces/w1/projects": { items: [], total: 0 },
    });
    const first = renderRoot();
    expect(await screen.findByText("at /w/w1")).toBeInTheDocument();
    first.unmount();

    localStorage.setItem("rcd.lastProject", JSON.stringify({ workspaceId: "w1" }));
    renderRoot();
    expect(await screen.findByText("at /w/w1")).toBeInTheDocument();
  });

  it("opens the first workspace when the last one is no longer listed", async () => {
    localStorage.setItem("rcd.lastProject", JSON.stringify({ workspaceId: "old" }));
    mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "GET /api/v1/workspaces": [{ id: "w2", name: "Other", role: "Member" }],
    });
    renderRoot();
    expect(await screen.findByText("at /w/w2")).toBeInTheDocument();
  });
});

describe("AppShell", () => {
  function renderShell(route: string, permissions: string[]) {
    const api = mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "POST /api/v1/auth/logout": [204, null],
      "GET /api/v1/workspaces": [{ id: "w1", name: "IT314", role: "Owner" }],
      "GET /api/v1/workspaces/w1/projects": { items: [{ id: "p1", name: "RCD" }], total: 1 },
      "GET /api/v1/notifications/counts": { unread: 0, groups: {} },
      "GET /api/v1/projects/p1/channels": [],
      "GET /api/v1/me/permissions": { permissions, protected_only: [], role: { name: "PM" } },
    });
    const view = renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<p>home</p>} />
          <Route path="/w/:workspaceId" element={<p>workspace</p>} />
          <Route path="/w/:workspaceId/p/:projectId/*" element={<p>project</p>} />
        </Route>
        <Route path="/login" element={<p>login page</p>} />
      </Routes>,
      { route, restoreSession: true },
    );
    return { ...view, ...api };
  }

  it("shows the project navigation, the new-requirement action and compliance for a manager", async () => {
    const { user } = renderShell("/w/w1/p/p1", ["req.propose", "audit.export"]);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Home" })).toHaveAttribute("href", "/w/w1/p/p1");
    expect(within(nav).getByRole("link", { name: "Findings" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/findings",
    );
    expect(await within(nav).findByRole("link", { name: "Compliance" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: "Members & roles" })).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("rcd.lastProject") ?? "{}")).toEqual({
      workspaceId: "w1",
      projectId: "p1",
    });
    await user.click(await screen.findByRole("button", { name: "+ New requirement" }));
    expect(screen.getByText("project")).toBeInTheDocument();
  });

  it("shows compliance to a sign-off reviewer or a protector, and hides actions from others", async () => {
    const first = renderShell("/w/w1/p/p1", ["protected.signoff"]);
    expect(await screen.findByRole("link", { name: "Compliance" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "+ New requirement" })).not.toBeInTheDocument();
    first.unmount();

    const second = renderShell("/w/w1/p/p1", ["req.protect"]);
    expect(await screen.findByRole("link", { name: "Compliance" })).toBeInTheDocument();
    second.unmount();

    renderShell("/w/w1/p/p1", []);
    await screen.findByRole("link", { name: "Findings" });
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: "Compliance" })).not.toBeInTheDocument();
  });

  it("signs out from the avatar with the user's initials", async () => {
    const { user } = renderShell("/w/w1", []);
    const avatar = await screen.findByRole("button", { name: "Sign out Parth Agrawal" });
    expect(avatar).toHaveTextContent("PA");
    expect(screen.queryByRole("link", { name: "Findings" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/w/w1");
    expect(JSON.parse(localStorage.getItem("rcd.lastProject") ?? "{}")).toEqual({ workspaceId: "w1" });
    await user.click(avatar);
    expect(await screen.findByText("login page")).toBeInTheDocument();
  });

  it("shows a placeholder avatar and no workspace links outside a workspace", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => undefined)));
    renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<p>home</p>} />
        </Route>
      </Routes>,
    );
    expect(screen.getByRole("button", { name: "Sign out" })).toHaveTextContent("?");
  });

  it("shows no initial for a blank name", async () => {
    mockApi({ "POST /api/v1/auth/refresh": TOKEN, "GET /api/v1/auth/me": { ...ME, full_name: "" } });
    renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<p>home</p>} />
        </Route>
      </Routes>,
      { restoreSession: true },
    );
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(3));
    expect(screen.getByRole("button", { name: /Sign out/ })).toHaveTextContent(/^$/);
    expect(screen.queryByRole("link", { name: "Projects" })).not.toBeInTheDocument();
    expect(localStorage.getItem("rcd.lastProject")).toBeNull();
  });
});

describe("usePermissions", () => {
  it("reads workspace permissions, treating a missing protected-only list as empty", async () => {
    const { calls } = mockApi({
      "GET /api/v1/me/permissions": { permissions: ["member.invite"], role: null },
    });
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const client = new QueryClient();
    const { result } = renderHook(() => usePermissions({ workspaceId: "w1" }), {
      wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
    });
    await waitFor(() => expect(result.current.can("member.invite")).toBe(true));
    expect(result.current.role).toBeNull();
    expect(calls[0].path).toBe("/api/v1/me/permissions?workspace=w1");
  });

  it("drops protected-only grants", async () => {
    mockApi({
      "GET /api/v1/me/permissions": {
        permissions: ["finding.review", "req.read"],
        protected_only: ["finding.review"],
        role: { name: "Compliance Reviewer" },
      },
    });
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const client = new QueryClient();
    const { result } = renderHook(() => usePermissions({ projectId: "p1" }), {
      wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
    });
    await waitFor(() => expect(result.current.can("req.read")).toBe(true));
    expect(result.current.can("finding.review")).toBe(false);
    expect(result.current.role).toBe("Compliance Reviewer");
  });
});

describe("Drawer focus trap", () => {
  it("wraps Shift+Tab from the first control, and pulls focus back in from outside", async () => {
    const { user } = renderWithProviders(
      <>
        <button type="button">outside</button>
        <Drawer open title="Trap" onClose={() => undefined}>
          <button type="button">inner</button>
        </Drawer>
      </>,
    );
    const close = screen.getByRole("button", { name: "Close" });
    const inner = screen.getByRole("button", { name: "inner" });
    close.focus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(inner).toHaveFocus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(close).toHaveFocus();

    screen.getByRole("button", { name: "outside" }).focus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(inner).toHaveFocus();

    await user.keyboard("{Tab}");
    expect(close).toHaveFocus();
    await user.keyboard("a");
    expect(close).toHaveFocus();
  });
});

describe("SourceBadge", () => {
  it("names each source in words", () => {
    render(
      <>
        <SourceBadge source="AI" />
        <SourceBadge source="Rule" />
        <SourceBadge source="Person" />
      </>,
    );
    expect(screen.getByTitle("Found by a rule check")).toHaveTextContent("Rule");
    expect(screen.getByTitle("Raised by a person")).toHaveTextContent("Person");
    expect(screen.getByTitle(/Found by AI analysis/)).toHaveTextContent("AI");
  });
});

function Notifier() {
  const notify = useToast();
  return (
    <button type="button" onClick={() => notify("Saved")}>
      notify
    </button>
  );
}

describe("Toast", () => {
  it("dismisses a toast", async () => {
    const { user } = renderWithProviders(<Notifier />);
    await user.click(screen.getByRole("button", { name: "notify" }));
    expect(screen.getByText("Saved")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText("Saved")).not.toBeInTheDocument();
  });

  it("refuses to be used outside the provider", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => render(<Notifier />)).toThrow("useToast must be used inside <ToastProvider>");
  });
});

describe("LoginPage", () => {
  it("says the session ended, returns to the page the user came from, and hides the note on error", async () => {
    mockApi({
      "POST /api/v1/auth/refresh": TOKEN,
      "GET /api/v1/auth/me": ME,
      "POST /api/v1/auth/logout": [204, null],
    });
    function Expire() {
      return (
        <button type="button" onClick={() => triggerUnauthorized()}>
          expire
        </button>
      );
    }
    const { user } = renderWithProviders(
      <Routes>
        <Route
          path="/login"
          element={
            <>
              <Expire />
              <LoginPage />
            </>
          }
        />
        <Route path="*" element={<Where />} />
      </Routes>,
      { route: "/login", restoreSession: true },
    );
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledTimes(2));
    await user.click(screen.getByRole("button", { name: "expire" }));
    expect(await screen.findByText("Your session ended. Sign in again to continue.")).toBeInTheDocument();

    // A garbled answer is not an ApiError: the page shows its own generic message.
    vi.stubGlobal("fetch", vi.fn(async () => new Response("garbled", { status: 200 })));
    await user.type(screen.getByLabelText(/email/i), "a@b.c");
    await user.type(screen.getByLabelText(/password/i), "secret");
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Sign-in failed. Try again.");
    expect(screen.queryByText("Your session ended. Sign in again to continue.")).not.toBeInTheDocument();
  });

  it("goes back to where the visitor was sent from", async () => {
    mockApi({ "POST /api/v1/auth/login": TOKEN, "GET /api/v1/auth/me": ME });
    function Bounce() {
      return <RequireAuth>{null}</RequireAuth>;
    }
    const { user } = renderWithProviders(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/findings" element={<Bounce />} />
        <Route path="*" element={<Where />} />
      </Routes>,
      { route: "/findings" },
    );
    await user.type(await screen.findByLabelText(/email/i), "a@b.c");
    await user.type(screen.getByLabelText(/password/i), "secret");
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => expect(screen.queryByLabelText(/email/i)).not.toBeInTheDocument());
  });
});

describe("SignupWithCodePage", () => {
  async function fill(user: ReturnType<typeof renderWithProviders>["user"]) {
    await user.type(screen.getByLabelText("Join code"), " K7QM-4XPA ");
    await user.type(screen.getByLabelText("Full name"), "Parth");
    await user.type(screen.getByLabelText("Work email"), "p@acme.in");
    await user.type(screen.getByLabelText("Password"), "a-long-password");
    await user.click(screen.getByRole("button", { name: "Create account and join" }));
  }

  it("opens the home page when the join named no workspace", async () => {
    mockApi({
      "POST /api/v1/auth/signup": { ...TOKEN, join_status: "joined", workspace_id: null },
      "GET /api/v1/auth/me": ME,
    });
    const { user } = renderWithProviders(
      <Routes>
        <Route path="/signup" element={<SignupWithCodePage />} />
        <Route path="*" element={<Where />} />
      </Routes>,
      { route: "/signup" },
    );
    await fill(user);
    expect(await screen.findByText("at /")).toBeInTheDocument();
  });

  it("shows a generic message for an answer it cannot read", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("garbled", { status: 200 })));
    const { user } = renderWithProviders(<SignupWithCodePage />, { route: "/signup" });
    await fill(user);
    expect(await screen.findByRole("alert")).toHaveTextContent("Sign-up failed. Try again.");
  });

  it("shows a field error from the server", async () => {
    mockApi({
      "POST /api/v1/auth/signup": [
        422,
        {
          error: {
            code: "validation_error",
            message: "Check the form",
            details: [{ field: "password", message: "Too short" }],
          },
        },
      ],
    });
    const { user } = renderWithProviders(<SignupWithCodePage />, { route: "/signup" });
    await fill(user);
    expect(await screen.findByRole("alert")).toHaveTextContent("Check the form");
    expect(screen.getByText("Too short")).toBeInTheDocument();
  });
});

describe("FindingsPrototype", () => {
  it("shows the sample findings with their evidence marked", () => {
    renderWithProviders(<FindingsPrototype />);
    expect(screen.getByRole("heading", { name: "Findings" })).toBeInTheDocument();
    expect(document.querySelectorAll("mark").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "All prototypes" })).toHaveAttribute(
      "href",
      "/prototypes",
    );
  });
});
