import { afterEach, describe, expect, it, vi } from "vitest";
import { getAccessToken, setAccessToken } from "../src/api/client";
import { CreateAccountPage } from "../src/features/auth/CreateAccountPage";
import { VerifyEmailPage } from "../src/features/auth/VerifyEmailPage";
import { LoginPage } from "../src/features/auth/LoginPage";
import { mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

// Open sign-up (ADR-37): a new organisation creates its account and workspace itself, but only
// when the server says open sign-up is on.

const OPTIONS = "GET /api/v1/auth/signup-options";
const ME = {
  id: "u1",
  email: "asha@acme.in",
  full_name: "Asha Founder",
  platform_role: null,
  is_active: true,
  created_at: "2026-11-20T00:00:00Z",
  memberships: [],
};

afterEach(() => {
  setAccessToken(null);
  vi.unstubAllGlobals();
});

describe("the account tabs", () => {
  it("offer Create account when open sign-up is on", async () => {
    mockApi({ [OPTIONS]: { open_signup: true } });
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });

    expect(await screen.findByRole("link", { name: "Create account" })).toHaveAttribute(
      "href",
      "/register",
    );
    expect(screen.getByRole("link", { name: "Join with a code" })).toBeInTheDocument();
  });

  it("stay Sign in and Join with a code when open sign-up is off", async () => {
    const { fetchMock } = mockApi({ [OPTIONS]: { open_signup: false } });
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: "Create account" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Join with a code" })).toBeInTheDocument();
  });

  it("treat a server without the options route as invite-only", async () => {
    const { fetchMock } = mockApi({}); // every route answers 404
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: "Create account" })).not.toBeInTheDocument();
  });
});

describe("CreateAccountPage", () => {
  async function fillIn(user: ReturnType<typeof renderWithProviders>["user"]) {
    await user.type(await screen.findByLabelText("Organisation or team name"), " Acme Payments ");
    await user.type(screen.getByLabelText("Full name"), "Asha Founder");
    await user.type(screen.getByLabelText("Work email"), " asha@acme.in ");
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.click(screen.getByRole("button", { name: "Create account and workspace" }));
  }

  it("sends the verification link and says to check the inbox, without signing in", async () => {
    const { calls } = mockApi({
      [OPTIONS]: { open_signup: true },
      "POST /api/v1/auth/register": [202, { status: "verification_sent", expires_in_hours: 24 }],
    });
    const { user } = renderWithProviders(<CreateAccountPage />, {
      route: "/register",
      path: "/register",
    });

    await fillIn(user);

    expect(await screen.findByRole("heading", { name: "Check your inbox" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("asha@acme.in");
    expect(screen.getByRole("status")).toHaveTextContent("24 hours");
    const registerCall = calls.find((call) => call.path === "/api/v1/auth/register");
    expect(JSON.parse(String(registerCall?.body))).toEqual({
      workspace_name: "Acme Payments",
      full_name: "Asha Founder",
      email: "asha@acme.in",
      password: "correct-horse-battery",
    });
    expect(getAccessToken()).toBeNull();
    expect(calls.some((call) => call.path === "/api/v1/auth/me")).toBe(false);
  });

  it("can go back to the form from the inbox screen", async () => {
    mockApi({
      [OPTIONS]: { open_signup: true },
      "POST /api/v1/auth/register": [202, { status: "verification_sent", expires_in_hours: 24 }],
    });
    const { user } = renderWithProviders(<CreateAccountPage />, {
      route: "/register",
      path: "/register",
    });
    await fillIn(user);

    await user.click(await screen.findByRole("button", { name: "go back and try again" }));

    expect(screen.getByLabelText("Work email")).toHaveValue("asha@acme.in");
    expect(screen.getByLabelText("Organisation or team name")).toHaveValue(" Acme Payments ");
  });

  it("shows the server's refusal and field errors", async () => {
    mockApi({
      [OPTIONS]: { open_signup: true },
      "POST /api/v1/auth/register": [
        400,
        {
          error: {
            code: "weak_password",
            message: "The password is too weak.",
            details: [{ field: "password", message: "Use at least 12 characters." }],
          },
        },
      ],
    });
    const { user } = renderWithProviders(<CreateAccountPage />, {
      route: "/register",
      path: "/register",
    });

    await fillIn(user);

    expect(await screen.findByRole("alert")).toHaveTextContent("The password is too weak.");
    expect(screen.getByText("Use at least 12 characters.")).toBeInTheDocument();
  });

  it("points to join codes when open sign-up is off", async () => {
    mockApi({ [OPTIONS]: { open_signup: false } });
    renderWithProviders(<CreateAccountPage />, { route: "/register", path: "/register" });

    expect(await screen.findByText(/invitation only/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "I have a join code" })).toHaveAttribute(
      "href",
      "/signup",
    );
    expect(screen.queryByLabelText("Organisation or team name")).not.toBeInTheDocument();
  });
});

describe("VerifyEmailPage", () => {
  const SIGNED_UP = {
    access_token: "jwt",
    token_type: "bearer",
    expires_in: 3600,
    user: ME,
    join_status: "joined",
    workspace_id: "w-new",
  };

  it("waits for a click, then creates the account and opens the new workspace", async () => {
    const { calls } = mockApi({
      "POST /api/v1/auth/register/verify": [201, SIGNED_UP],
      "GET /api/v1/auth/me": ME,
    });
    const { user } = renderWithProviders(<VerifyEmailPage />, {
      route: "/verify-email?token=tok-123",
      path: "/verify-email",
    });

    const confirm = await screen.findByRole("button", { name: "Confirm and open my workspace" });
    expect(calls.some((call) => call.path === "/api/v1/auth/register/verify")).toBe(false);
    await user.click(confirm);

    await waitFor(() => expect(screen.getByText("navigated away")).toBeInTheDocument());
    const verifyCall = calls.find((call) => call.path === "/api/v1/auth/register/verify");
    expect(JSON.parse(String(verifyCall?.body))).toEqual({ token: "tok-123" });
    expect(getAccessToken()).toBe("jwt");
  });

  it("explains an expired or used link and offers a new one", async () => {
    mockApi({
      "POST /api/v1/auth/register/verify": [
        400,
        { error: { code: "verification_invalid", message: "This link is invalid or expired." } },
      ],
    });
    const { user } = renderWithProviders(<VerifyEmailPage />, {
      route: "/verify-email?token=old",
      path: "/verify-email",
    });

    await user.click(await screen.findByRole("button", { name: "Confirm and open my workspace" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("This link is invalid or expired.");
    expect(screen.getByRole("link", { name: "Create your account again" })).toHaveAttribute(
      "href",
      "/register",
    );
    expect(screen.getByRole("button", { name: "Confirm and open my workspace" })).toBeDisabled();
  });

  it("says the link is incomplete when there is no token", () => {
    renderWithProviders(<VerifyEmailPage />, { route: "/verify-email", path: "/verify-email" });
    expect(screen.getByRole("heading", { name: "Link incomplete" })).toBeInTheDocument();
  });
});
