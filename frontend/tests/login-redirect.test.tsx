import { afterEach, describe, expect, it, vi } from "vitest";
import { setAccessToken } from "../src/api/client";
import { LoginPage } from "../src/features/auth/LoginPage";
import { mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

// After sign-in the page returns to where RequireAuth sent the user from. That target must stay
// inside the app: "//host" or "/\host" would leave it (react-router GHSA-wrjc-x8rr-h8h6).
const navigate = vi.fn();
let state: unknown = null;

vi.mock("react-router-dom", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router-dom")>();
  return {
    ...actual,
    useNavigate: () => navigate,
    useLocation: () => ({ pathname: "/login", search: "", hash: "", key: "test", state }),
  };
});

afterEach(() => {
  setAccessToken(null);
  navigate.mockReset();
  state = null;
  vi.unstubAllGlobals();
});

async function signInWith(from: unknown): Promise<unknown> {
  state = from === undefined ? null : { from };
  mockApi({
    "POST /api/v1/auth/login": { access_token: "jwt", token_type: "bearer", expires_in: 3600 },
    "GET /api/v1/auth/me": {
      id: "u1",
      email: "riya@acme.in",
      full_name: "Riya Kumar",
      platform_role: null,
      is_active: true,
      created_at: "2026-10-01T00:00:00Z",
      memberships: [],
    },
  });
  const { user } = renderWithProviders(<LoginPage />);
  await user.type(screen.getByLabelText("Work email"), "riya@acme.in");
  await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledTimes(1));
  return navigate.mock.calls[0][0];
}

describe("LoginPage return target", () => {
  it("returns to the page the user was sent from", async () => {
    expect(await signInWith("/w/ws1/p/p1/findings?status=open")).toBe(
      "/w/ws1/p/p1/findings?status=open",
    );
  });

  it("goes home when there is nowhere to return to", async () => {
    expect(await signInWith(undefined)).toBe("/");
  });

  it.each([
    ["a protocol-relative URL", "//evil.example/phish"],
    ["a backslash URL", "/\\evil.example/phish"],
    ["an absolute URL", "https://evil.example/phish"],
    ["a javascript: URL", "javascript:alert(1)"],
    ["a non-string", { pathname: "//evil.example" }],
  ])("never follows %s off the app", async (_label, from) => {
    expect(await signInWith(from)).toBe("/");
  });
});
