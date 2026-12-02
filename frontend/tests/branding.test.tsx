import { afterEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import { AppShell } from "../src/app/AppShell";
import { BrandMark } from "../src/components/BrandMark";
import { AuthLayout } from "../src/features/auth/AuthLayout";
import { CreateAccountPage } from "../src/features/auth/CreateAccountPage";
import { LoginPage } from "../src/features/auth/LoginPage";
import { SignupWithCodePage } from "../src/features/auth/SignupWithCodePage";
import { HelpPage } from "../src/features/help/HelpPage";
import { mockApi, renderWithProviders, screen } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("CohereSpace branding", () => {
  it("renders the compact icon and full logo assets in BrandMark", () => {
    const { container, rerender } = renderWithProviders(<BrandMark size={28} />);
    const iconImg = container.querySelector("img.brand-icon");
    expect(iconImg).toHaveAttribute("src", "/CohereSpace%20icon.png");
    expect(iconImg).toHaveAttribute("width", "28");
    expect(iconImg).toHaveAttribute("height", "28");

    rerender(<BrandMark variant="full" alt="CohereSpace" />);
    const fullImg = container.querySelector(".brand-full img");
    expect(fullImg).toHaveAttribute("src", "/CohereSpace%20full%20logo.png");
    expect(fullImg).toHaveAttribute("alt", "CohereSpace");
  });

  it("uses CohereSpace branding in the AppShell header while keeping navigation intact", async () => {
    mockApi({
      "GET /api/v1/workspaces": [{ id: "w1", name: "Acme", role: "Owner" }],
      "GET /api/v1/notifications/counts": { unread: 0, groups: {} },
      "GET /api/v1/me/permissions": { permissions: [], protected_only: [], role: { name: "Owner" } },
    });
    const { container } = renderWithProviders(
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/w/:workspaceId" element={<p>workspace view</p>} />
        </Route>
      </Routes>,
      { route: "/w/w1" },
    );
    const homeLink = screen.getByRole("link", { name: "CohereSpace home" });
    expect(homeLink).toHaveAttribute("href", "/");
    expect(container.querySelector(".logo-full img")).toHaveAttribute(
      "src",
      "/CohereSpace%20full%20logo.png",
    );
    expect(container.querySelector("img.logo-compact")).toHaveAttribute(
      "src",
      "/CohereSpace%20icon.png",
    );
    expect(await screen.findByRole("link", { name: "Projects" })).toHaveAttribute("href", "/w/w1");
    expect(screen.getByRole("link", { name: "Members & roles" })).toHaveAttribute(
      "href",
      "/w/w1/members",
    );
    expect(screen.queryByText(/Conflict Detector/i)).not.toBeInTheDocument();
  });

  it("renders CohereSpace branding across desktop and compact AuthLayout headers", () => {
    const { container } = renderWithProviders(
      <AuthLayout>
        <h1>Sign in</h1>
      </AuthLayout>,
    );
    expect(container.querySelector(".auth-brand-full img")).toHaveAttribute(
      "src",
      "/CohereSpace%20full%20logo.png",
    );
    const compact = container.querySelector(".auth-brand-compact");
    expect(compact?.querySelector("img.brand-icon")).toHaveAttribute(
      "src",
      "/CohereSpace%20icon.png",
    );
    expect(compact).toHaveTextContent("CohereSpace");
    expect(screen.queryByText(/Requirements Conflict Detector/i)).not.toBeInTheDocument();
  });

  it("preserves LoginPage, CreateAccountPage, and SignupWithCodePage forms with CohereSpace branding", async () => {
    mockApi({ "GET /api/v1/auth/signup-options": { open_signup: true } });

    const loginView = renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(loginView.container.querySelector(".auth-brand-compact")).toHaveTextContent("CohereSpace");
    loginView.unmount();

    const registerView = renderWithProviders(<CreateAccountPage />, {
      route: "/register",
      path: "/register",
    });
    expect(await screen.findByRole("heading", { name: "Start your workspace" })).toBeInTheDocument();
    expect(screen.getByLabelText("Organisation or team name")).toBeInTheDocument();
    expect(registerView.container.querySelector(".auth-brand-full img")).toHaveAttribute(
      "src",
      "/CohereSpace%20full%20logo.png",
    );
    registerView.unmount();

    const signupView = renderWithProviders(<SignupWithCodePage />, {
      route: "/signup",
      path: "/signup",
    });
    expect(screen.getByRole("heading", { name: "Join your team" })).toBeInTheDocument();
    expect(screen.getByLabelText("Join code")).toBeInTheDocument();
    expect(signupView.container.querySelector(".auth-brand-compact")).toHaveTextContent("CohereSpace");
  });

  it("uses CohereSpace branding on HelpPage instead of legacy RCD naming", () => {
    renderWithProviders(<HelpPage />, { route: "/help" });
    expect(
      screen.getByText(/CohereSpace reads a Software Requirements Specification/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/\bRCD\b/)).not.toBeInTheDocument();
  });
});
