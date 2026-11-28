// Coverage for workspace and project pages, joining and the members board (US-24, US-25, US-26).
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "../src/app/auth";
import { Tabs } from "../src/components/Tabs";
import { JoinPage } from "../src/features/members/JoinPage";
import { MembersPage } from "../src/features/members/MembersPage";
import { WorkspaceCreate } from "../src/features/members/WorkspaceCreate";
import { lastProject } from "../src/features/projects/api";
import { ProjectHomePage } from "../src/features/projects/ProjectHomePage";
import { ProjectSwitcher } from "../src/features/projects/ProjectSwitcher";
import { WorkspaceHomePage } from "../src/features/projects/WorkspaceHomePage";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const SIGNED_IN = {
  "POST /api/v1/auth/refresh": { access_token: "t" },
  "GET /api/v1/auth/me": { id: "u1", full_name: "Asha Rao", platform_role: "user", memberships: [] },
};
const perms = (permissions: string[]) => ({
  "GET /api/v1/me/permissions": { role: { name: "Analyst" }, permissions, protected_only: [] },
});
const WORKSPACES = [
  { id: "w1", name: "Acme Bank", created_at: "", role: { id: "r", name: "Owner", is_default: true }, joined_at: "" },
  { id: "w2", name: "Beta", created_at: "", role: { id: "r", name: "Developer", is_default: true }, joined_at: "" },
];
const project = (id: string, name: string, status: string, description: string | null = null) => ({
  id,
  workspace_id: "w1",
  name,
  description,
  status,
  context_version: 2,
});
const PROJECTS = {
  items: [project("p1", "Mobile", "active", "The app"), project("p2", "Portal", "setup")],
  total: 2,
  limit: 100,
  offset: 0,
};

/** Renders the children once the session is restored, so pages see a signed-in user. */
function SignedIn({ children }: { children: ReactNode }) {
  const { restoring } = useAuth();
  return restoring ? null : <>{children}</>;
}

function Where() {
  const location = useLocation();
  return <p data-testid="where">{location.pathname + location.search}</p>;
}

describe("ProjectHomePage", () => {
  const route = { route: "/w/w1/p/p1", path: "/w/:workspaceId/p/:projectId", restoreSession: true };

  it("greets the member, shows the status and the documents, and opens the upload", async () => {
    mockApi({
      ...SIGNED_IN,
      ...perms(["doc.upload"]),
      "GET /api/v1/projects/p1": project("p1", "Mobile", "active"),
      "GET /api/v1/projects/p1/documents": {
        items: [{ document_id: "d1", filename: "srs.pdf", status: "done", requirement_count: 3 }],
        total: 1,
        limit: 50,
        offset: 0,
      },
    });
    const { user } = renderWithProviders(<ProjectHomePage />, route);
    expect(screen.getByText("Loading project…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Hello, Asha" })).toBeInTheDocument();
    expect(screen.getByText("Mobile · context v2")).toBeInTheDocument();
    expect(screen.getByText("Active — analysis enabled")).toBeInTheDocument();
    expect(await screen.findByText("srs.pdf")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View requirements" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/requirements",
    );
    await user.click(await screen.findByRole("button", { name: "Upload SRS" }));
    expect(screen.getByRole("dialog", { name: "Upload SRS" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog", { name: "Upload SRS" })).not.toBeInTheDocument();
  });

  it("explains a project in setup with no documents, for a member who cannot upload", async () => {
    mockApi({
      ...perms([]),
      "GET /api/v1/projects/p1": project("p1", "Mobile", "setup"),
      "GET /api/v1/projects/p1/documents": { items: [], total: 0, limit: 50, offset: 0 },
    });
    renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByText("Setup — analysis waits for the project context")).toBeInTheDocument();
    expect(await screen.findByText("No documents yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upload SRS" })).not.toBeInTheDocument();
  });

  it("offers the upload to a baseline manager even before the documents load", async () => {
    mockApi({ ...perms(["baseline.manage"]), "GET /api/v1/projects/p1": project("p1", "M", "active") });
    renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByRole("button", { name: "Upload SRS" })).toBeInTheDocument();
    expect(screen.queryByText("No documents yet.")).not.toBeInTheDocument();
  });

  it("says when the project does not exist or is not the member's", async () => {
    mockApi({});
    renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByText("This project does not exist or you have no access.")).toBeInTheDocument();
  });

  it("treats a null answer as no access", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("null", { status: 200 })));
    renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByText("This project does not exist or you have no access.")).toBeInTheDocument();
  });

  it("shows a generic message for a failure that is not an Error", async () => {
    const odd = { ok: true, status: 200, text: () => Promise.reject("broken body") };
    vi.stubGlobal("fetch", vi.fn(async () => odd));
    renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByText("Failed to load project.")).toBeInTheDocument();
  });

  it("shows another failure with a retry", async () => {
    const { fetchMock } = mockApi({
      "GET /api/v1/projects/p1": [500, { error: { code: "boom", message: "Database down" } }],
    });
    const { user } = renderWithProviders(<ProjectHomePage />, { ...route, restoreSession: false });
    expect(await screen.findByRole("heading", { name: "Could not load project" })).toBeInTheDocument();
    expect(screen.getByText("Database down")).toBeInTheDocument();
    const before = fetchMock.mock.calls.length;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(before));
  });
});

describe("ProjectSwitcher (US-24)", () => {
  it("asks for a workspace first and opens the one chosen", async () => {
    mockApi({ "GET /api/v1/workspaces": WORKSPACES });
    const { user } = renderWithProviders(
      <>
        <ProjectSwitcher />
        <Where />
      </>,
    );
    const select = screen.getByLabelText("Workspace");
    expect(screen.getByRole("option", { name: "Choose a workspace" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Project")).not.toBeInTheDocument();
    await screen.findByRole("option", { name: "Beta" });
    await user.selectOptions(select, "w2");
    expect(screen.getByTestId("where")).toHaveTextContent("/w/w2");
    expect(lastProject()).toEqual({ workspaceId: "w2" });
  });

  it("switches project inside the workspace and marks projects in setup", async () => {
    mockApi({ "GET /api/v1/workspaces": WORKSPACES, "GET /api/v1/workspaces/w1/projects": PROJECTS });
    const { user } = renderWithProviders(
      <>
        <ProjectSwitcher workspaceId="w1" />
        <Where />
      </>,
    );
    const select = screen.getByLabelText("Project");
    expect(screen.getByRole("option", { name: "Choose a project" })).toBeInTheDocument();
    await screen.findByRole("option", { name: "Portal (Setup)" });
    await user.selectOptions(select, "p1");
    expect(screen.getByTestId("where")).toHaveTextContent("/w/w1/p/p1");
    expect(lastProject()).toEqual({ workspaceId: "w1", projectId: "p1" });
  });

  it("shows the current project without a placeholder", async () => {
    mockApi({ "GET /api/v1/workspaces": WORKSPACES, "GET /api/v1/workspaces/w1/projects": PROJECTS });
    renderWithProviders(<ProjectSwitcher workspaceId="w1" projectId="p1" />);
    await screen.findByRole("option", { name: "Mobile" });
    expect(screen.queryByRole("option", { name: "Choose a project" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Project")).toHaveValue("p1");
  });
});

describe("WorkspaceHomePage", () => {
  const route = { route: "/w/w1", path: "/w/:workspaceId" };

  it("lists the projects with their status and the member's role", async () => {
    mockApi({ "GET /api/v1/workspaces": WORKSPACES, "GET /api/v1/workspaces/w1/projects": PROJECTS });
    renderWithProviders(<WorkspaceHomePage actions={<button type="button">New project</button>} />, route);
    expect(await screen.findByRole("heading", { name: "Acme Bank" })).toBeInTheDocument();
    expect(await screen.findByText("2 projects · your role: Owner")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Mobile" })).toHaveAttribute("href", "/w/w1/p/p1");
    expect(screen.getByText("The app")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Setup")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New project" })).toBeInTheDocument();
  });

  it("falls back to a generic title and says when there are no projects", async () => {
    mockApi({
      "GET /api/v1/workspaces": [],
      "GET /api/v1/workspaces/w1/projects": { items: [], total: 0, limit: 100, offset: 0 },
    });
    renderWithProviders(<WorkspaceHomePage />, route);
    expect(screen.getByRole("heading", { name: "Workspace" })).toBeInTheDocument();
    expect(await screen.findByText("No projects yet.")).toBeInTheDocument();
    expect(screen.getByText("0 projects")).toBeInTheDocument();
  });
});

describe("WorkspaceCreate (US-24)", () => {
  it("creates the workspace and opens its first project form", async () => {
    const { calls } = mockApi({ "POST /api/v1/workspaces": [201, { id: "w9", name: "Acme" }] });
    const { user } = renderWithProviders(<WorkspaceCreate />, { route: "/workspaces/new", path: "/workspaces/new" });
    expect(screen.getByRole("button", { name: "Create workspace" })).toBeDisabled();
    await user.type(screen.getByLabelText("Workspace name"), " Acme ");
    await user.click(screen.getByRole("button", { name: "Create workspace" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls[0].body))).toEqual({ name: "Acme" });
  });

  it("shows the server's refusal and a generic failure", async () => {
    const { fetchMock } = mockApi({
      "POST /api/v1/workspaces": [403, { error: { code: "forbidden", message: "Not allowed here" } }],
    });
    const { user } = renderWithProviders(<WorkspaceCreate />);
    await user.type(screen.getByLabelText("Workspace name"), "Acme");
    await user.click(screen.getByRole("button", { name: "Create workspace" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not allowed here");
    fetchMock.mockImplementationOnce(async () => new Response("{bad", { status: 201 }));
    await user.click(screen.getByRole("button", { name: "Create workspace" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not create the workspace.");
  });
});

describe("JoinPage (US-25)", () => {
  function renderJoin(route: string, routes: Record<string, unknown>) {
    const mocks = mockApi({ ...SIGNED_IN, ...routes });
    const view = renderWithProviders(
      <SignedIn>
        <JoinPage />
        <Where />
      </SignedIn>,
      { route, path: route.startsWith("/join/") ? "/join/:code" : "/join", restoreSession: true },
    );
    return { ...mocks, ...view };
  }

  function renderSignedOut(route: string) {
    mockApi({});
    renderWithProviders(
      <Routes>
        <Route path="/join" element={<JoinPage />} />
        <Route path="/join/:code" element={<JoinPage />} />
        <Route path="/signup" element={<Where />} />
      </Routes>,
      { route },
    );
  }

  it("sends a signed-out visitor with a link to sign-up with the code filled in", async () => {
    renderSignedOut("/join/K7QM 4XPA");
    expect(await screen.findByTestId("where")).toHaveTextContent("/signup?code=K7QM%204XPA");
  });

  it("sends a signed-out visitor without a code to plain sign-up", async () => {
    renderSignedOut("/join");
    expect(await screen.findByTestId("where")).toHaveTextContent(/^\/signup$/);
  });

  it("joins a project from a link", async () => {
    const { calls } = renderJoin("/join/K7QM-4XPA", {
      "POST /api/v1/join": { status: "joined", workspace_id: "w1", project_id: "p1", join_request_id: null },
    });
    const input = await screen.findByLabelText("Join code");
    expect(input).toHaveValue("K7QM-4XPA");
    fireEvent.submit(input.closest("form")!);
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.path === "/api/v1/join")!.body))).toEqual({ code: "K7QM-4XPA" });
  });

  it("joins a workspace from a typed code", async () => {
    renderJoin("/join", {
      "POST /api/v1/join": { status: "joined", workspace_id: "w1", project_id: null, join_request_id: null },
    });
    const input = await screen.findByLabelText("Join code");
    fireEvent.change(input, { target: { value: " ABCD " } });
    fireEvent.submit(input.closest("form")!);
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
  });

  it("explains a pending approval", async () => {
    renderJoin("/join/K7", {
      "POST /api/v1/join": { status: "pending_approval", workspace_id: "w1", project_id: null, join_request_id: "j" },
    });
    fireEvent.submit((await screen.findByLabelText("Join code")).closest("form")!);
    expect(await screen.findByRole("heading", { name: "Request sent" })).toBeInTheDocument();
    expect(screen.getByText(/will approve your request/)).toBeInTheDocument();
  });

  it("shows the refusal, and a generic message otherwise", async () => {
    const { fetchMock } = renderJoin("/join/K7", {
      "POST /api/v1/join": [400, { error: { code: "join_refused", message: "That code does not work" } }],
    });
    const form = (await screen.findByLabelText("Join code")).closest("form")!;
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("That code does not work");
    fetchMock.mockImplementationOnce(async () => new Response("{bad", { status: 200 }));
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not join. Try again.");
  });
});

describe("MembersPage", () => {
  it("shows the workspace's tabs, with join codes for those who manage them", async () => {
    mockApi({ "GET /api/v1/workspaces": WORKSPACES, ...perms(["joincode.manage"]) });
    const { user } = renderWithProviders(<MembersPage />, { route: "/w/w1/members", path: "/w/:workspaceId/members" });
    expect(await screen.findByRole("heading", { name: "Acme Bank workspace" })).toBeInTheDocument();
    await user.click(await screen.findByRole("tab", { name: "Join codes" }));
    expect(screen.getByRole("tab", { name: "Join codes" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("tab", { name: "Roles" }));
    expect(screen.getByRole("tab", { name: "Roles" })).toHaveAttribute("aria-selected", "true");
  });

  it("hides join codes from other members", async () => {
    const { fetchMock } = mockApi(perms([]));
    renderWithProviders(<MembersPage />, { route: "/w/w1/members", path: "/w/:workspaceId/members" });
    expect(screen.getByRole("heading", { name: "Workspace workspace" })).toBeInTheDocument();
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("tab", { name: "Join codes" })).not.toBeInTheDocument();
  });
});

describe("Tabs keyboard", () => {
  it("ignores keys other than the arrows, Home and End", () => {
    const onSelect = vi.fn();
    renderWithProviders(
      <Tabs label="T" tabs={[{ id: "a", label: "A" }, { id: "b", label: "B" }]} selected="a" onSelect={onSelect}>
        <p>panel</p>
      </Tabs>,
    );
    const tab = screen.getByRole("tab", { name: "A" });
    fireEvent.keyDown(tab, { key: "Enter" });
    expect(onSelect).not.toHaveBeenCalled();
    fireEvent.keyDown(tab, { key: "ArrowLeft" });
    expect(onSelect).toHaveBeenLastCalledWith("b");
    fireEvent.keyDown(screen.getByRole("tab", { name: "B" }), { key: "ArrowRight" });
    expect(onSelect).toHaveBeenLastCalledWith("a");
    fireEvent.keyDown(tab, { key: "ArrowRight" });
    expect(onSelect).toHaveBeenLastCalledWith("b");
    fireEvent.keyDown(screen.getByRole("tab", { name: "B" }), { key: "ArrowLeft" });
    expect(onSelect).toHaveBeenLastCalledWith("a");
    fireEvent.keyDown(tab, { key: "End" });
    expect(onSelect).toHaveBeenLastCalledWith("b");
    fireEvent.keyDown(tab, { key: "Home" });
    expect(onSelect).toHaveBeenLastCalledWith("a");
  });
});
