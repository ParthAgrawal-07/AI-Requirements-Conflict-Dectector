// Coverage for project creation, the setup wizard and uploads (US-01, US-03, US-24, US-60).
import { afterEach, describe, expect, it, vi } from "vitest";
import { Route, Routes } from "react-router-dom";
import type { DocumentRead } from "../src/api/types";
import { lastProject, rememberLastProject } from "../src/features/projects/api";
import { UploadDialog } from "../src/features/projects/UploadDialog";
import type { ProjectContext } from "../src/features/setup/api";
import { ProjectCreatePage } from "../src/features/setup/ProjectCreatePage";
import { ProjectSetupLayout } from "../src/features/setup/SetupBanner";
import { changedValues, SetupWizard, toForm } from "../src/features/setup/SetupWizard";
import { WorkspaceActions } from "../src/features/setup/WorkspaceActions";
import { fireEvent, mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
});

const perms = (permissions: string[]) => ({
  "GET /api/v1/me/permissions": {
    role: { id: "r", name: "Analyst", is_default: true },
    permissions,
    protected_only: [],
  },
});

const PROJECT = {
  id: "p1",
  workspace_id: "w1",
  name: "Bank",
  description: null,
  status: "setup",
  context_version: 0,
};

describe("WorkspaceActions (US-24)", () => {
  it("offers New workspace to a platform admin and New project to a project manager", async () => {
    mockApi({
      "POST /api/v1/auth/refresh": { access_token: "t" },
      "GET /api/v1/auth/me": { id: "u1", full_name: "Ana", platform_role: "platform_admin" },
      ...perms(["project.manage"]),
    });
    renderWithProviders(<WorkspaceActions />, {
      route: "/w/w1",
      path: "/w/:workspaceId",
      restoreSession: true,
    });
    expect(await screen.findByRole("link", { name: "New workspace" })).toHaveAttribute(
      "href",
      "/workspaces/new",
    );
    expect(await screen.findByRole("link", { name: "New project" })).toHaveAttribute(
      "href",
      "/w/w1/projects/new",
    );
  });

  it("offers nothing to a plain member", async () => {
    const { fetchMock } = mockApi(perms([]));
    renderWithProviders(<WorkspaceActions />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});

describe("ProjectCreatePage (US-24)", () => {
  const route = { route: "/w/w1/projects/new", path: "/w/:workspaceId/projects/new" };

  it("creates the project, remembers it and opens its setup", async () => {
    const { calls } = mockApi({ "POST /api/v1/workspaces/w1/projects": [201, PROJECT] });
    const { user } = renderWithProviders(<ProjectCreatePage />, route);
    const create = screen.getByRole("button", { name: "Create and set up" });
    expect(create).toBeDisabled();
    await user.type(screen.getByLabelText("Project name"), "  Bank  ");
    await user.click(create);
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls[0].body))).toEqual({ name: "Bank", description: null });
    expect(lastProject()).toEqual({ workspaceId: "w1", projectId: "p1" });
  });

  it("sends the description and shows the server's refusal", async () => {
    const { calls } = mockApi({
      "POST /api/v1/workspaces/w1/projects": [409, { error: { code: "taken", message: "Name taken" } }],
    });
    const { user } = renderWithProviders(<ProjectCreatePage />, route);
    await user.type(screen.getByLabelText("Project name"), "Bank");
    await user.type(screen.getByLabelText("Description (optional)"), " Retail ");
    await user.click(screen.getByRole("button", { name: "Create and set up" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Name taken");
    expect(JSON.parse(String(calls[0].body))).toEqual({ name: "Bank", description: "Retail" });
  });

  it("shows a generic message when the failure is not an API error", async () => {
    mockApi({ "POST /api/v1/workspaces/w1/projects": "{not json" });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("{not json", { status: 201 })),
    );
    const { user } = renderWithProviders(<ProjectCreatePage />, route);
    await user.type(screen.getByLabelText("Project name"), "Bank");
    await user.click(screen.getByRole("button", { name: "Create and set up" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not create the project.");
  });
});

describe("ProjectSetupLayout (US-60)", () => {
  it("shows the banner above the screen while the project is in setup", async () => {
    mockApi({
      "GET /api/v1/projects/p1": PROJECT,
      "GET /api/v1/projects/p1/context": { missing_fields: [] },
    });
    renderWithProviders(
      <Routes>
        <Route path="/w/:workspaceId/p/:projectId" element={<ProjectSetupLayout />}>
          <Route index element={<p>project screen</p>} />
        </Route>
      </Routes>,
      { route: "/w/w1/p/p1" },
    );
    expect(screen.getByText("project screen")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Open setup" })).toHaveAttribute(
      "href",
      "/w/w1/p/p1/setup",
    );
    expect(screen.queryByText(/Missing:/)).not.toBeInTheDocument();
  });
});

describe("SetupBanner without a context", () => {
  it("still shows the banner when the context cannot be read", async () => {
    mockApi({
      "GET /api/v1/projects/p1": PROJECT,
      "GET /api/v1/projects/p1/context": [500, { error: { code: "x", message: "down" } }],
    });
    renderWithProviders(<ProjectSetupLayout />, { route: "/w/w1/p/p1", path: "/w/:workspaceId/p/:projectId" });
    expect(await screen.findByRole("status")).toHaveTextContent(/Setup:/);
    expect(screen.queryByText(/Missing:/)).not.toBeInTheDocument();
  });
});

describe("projects api storage", () => {
  it("survives storage that is unavailable", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => rememberLastProject("w1")).not.toThrow();
    expect(lastProject()).toBeNull();
  });

  it("has nothing remembered at first", () => {
    expect(lastProject()).toBeNull();
  });
});

const DOC: DocumentRead = {
  document_id: "d1",
  project_id: "p1",
  filename: "srs.pdf",
  format: "pdf",
  size_bytes: 10,
  status: "done",
  progress_percent: 100,
  error_message: null,
  requirement_count: 4,
  import_mode: "proposals",
  stakeholder_group: null,
  uploaded_by: "u1",
  uploaded_at: "2026-11-01T00:00:00Z",
};

describe("UploadDialog (US-01)", () => {
  const file = new File(["%PDF"], "srs.pdf", { type: "application/pdf" });

  it("uploads as a baseline with the stakeholder group, then closes", async () => {
    const onClose = vi.fn();
    const { calls } = mockApi({
      ...perms(["baseline.manage"]),
      "POST /api/v1/projects/p1/documents": [201, DOC],
    });
    const { user } = renderWithProviders(<UploadDialog projectId="p1" open onClose={onClose} />);
    await user.upload(screen.getByLabelText("Document"), file);
    await user.click(await screen.findByLabelText(/Baseline — requirements/));
    await user.click(screen.getByLabelText(/Proposals — requirements/));
    await user.click(screen.getByLabelText(/Baseline — requirements/));
    await user.type(screen.getByLabelText("Stakeholder group (optional)"), " Ops ");
    await user.click(screen.getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("srs.pdf uploaded. Extracting requirements…")).toBeInTheDocument();
    expect(onClose).toHaveBeenCalledOnce();
    const form = calls.find((c) => c.method === "POST")!.body as FormData;
    expect(form.get("import_mode")).toBe("baseline");
    expect(form.get("stakeholder_group")).toBe("Ops");
  });

  it("says when the same file was uploaded before and omits an empty group", async () => {
    const { calls } = mockApi({
      ...perms([]),
      "POST /api/v1/projects/p1/documents": [201, { ...DOC, duplicate_of: "d0" }],
    });
    const { user } = renderWithProviders(<UploadDialog projectId="p1" open onClose={vi.fn()} />);
    await user.upload(screen.getByLabelText("Document"), file);
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(
      await screen.findByText("srs.pdf uploaded. The same file was uploaded before."),
    ).toBeInTheDocument();
    const form = calls.find((c) => c.method === "POST")!.body as FormData;
    expect(form.get("import_mode")).toBe("proposals");
    expect(form.has("stakeholder_group")).toBe(false);
  });

  it("shows the server's refusal, or a generic one", async () => {
    const { fetchMock } = mockApi({
      ...perms([]),
      "POST /api/v1/projects/p1/documents": [413, { error: { code: "too_big", message: "Too large" } }],
    });
    const { user } = renderWithProviders(<UploadDialog projectId="p1" open onClose={vi.fn()} />);
    const input = screen.getByLabelText("Document");
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too large");

    fetchMock.mockImplementationOnce(async () => new Response("{bad", { status: 201 }));
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Upload failed. Try again.");

    fireEvent.change(input, { target: { files: [] } });
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a PDF or Word file first.");
  });

  it("cancels and resets", async () => {
    const onClose = vi.fn();
    mockApi(perms([]));
    const { user } = renderWithProviders(<UploadDialog projectId="p1" open onClose={onClose} />);
    await user.type(screen.getByLabelText("Stakeholder group (optional)"), "Ops");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.getByLabelText("Stakeholder group (optional)")).toHaveValue("");
  });
});

const field = (name: string, status: "ai_drafted" | "confirmed" | null) => ({
  field: name,
  label: name,
  required: true,
  filled: status !== null,
  status,
});

const CONTEXT: ProjectContext = {
  project_id: "p1",
  project_status: "setup",
  context_version: 1,
  latest: {
    version: 1,
    values: { purpose: "Banking", scope_in: "Payments", actors: ["Customer"] },
    field_status: {},
    summary: null,
    source_document_id: null,
    created_at: "2026-11-01T00:00:00Z",
  },
  fields: [
    field("purpose", "ai_drafted"),
    field("scope", "confirmed"),
    field("actors", "ai_drafted"),
    field("environment", null),
  ] as ProjectContext["fields"],
  missing_fields: ["Environment"],
  required_confirmed: 1,
  required_total: 5,
};

const SAVED = { context: CONTEXT, created: true, activated: false, open_findings_to_rerun: 0 };
const wizardRoute = { route: "/w/w1/p/p1/setup", path: "/w/:workspaceId/p/:projectId/setup" };

describe("SetupWizard (US-60)", () => {
  it("labels AI drafts, confirms one as it is and saves", async () => {
    const { calls } = mockApi({
      ...perms(["project.context", "doc.upload"]),
      "GET /api/v1/projects/p1/documents": { items: [DOC], total: 1, limit: 50, offset: 0 },
      "GET /api/v1/projects/p1/context": CONTEXT,
      "PUT /api/v1/projects/p1/context": SAVED,
    });
    const { user } = renderWithProviders(<SetupWizard />, wizardRoute);
    expect(screen.getByText("Loading the project context…")).toBeInTheDocument();
    expect(await screen.findByText("1 of 5")).toBeInTheDocument();
    expect(screen.getByText(/missing: Environment/)).toBeInTheDocument();
    expect(screen.getAllByText("AI-drafted")).toHaveLength(2);
    expect(screen.getAllByText("confirmed").length).toBeGreaterThan(0);
    expect(screen.getByText("srs.pdf")).toBeInTheDocument();

    const confirms = await screen.findAllByLabelText(/The AI draft is right/);
    expect(confirms).toHaveLength(2);
    await user.click(confirms[0]);
    await user.click(confirms[1]);
    await user.click(confirms[1]);
    await user.type(screen.getByLabelText(/Out of scope/), "Loans");
    await user.type(screen.getByLabelText(/Operating environment/), "Web");
    await user.click(screen.getByRole("button", { name: "Save and confirm" }));

    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PUT")!.body))).toEqual({
      fields: { scope_out: "Loans", environment: "Web" },
      confirm: ["purpose"],
    });
  });

  it("opens the project once the context is confirmed, giving a reason when already active", async () => {
    const { calls } = mockApi({
      ...perms(["project.context"]),
      "GET /api/v1/projects/p1/documents": { items: [], total: 0, limit: 50, offset: 0 },
      "GET /api/v1/projects/p1/context": {
        ...CONTEXT,
        project_status: "active",
        missing_fields: [],
        latest: {
          ...CONTEXT.latest,
          values: { purpose: "B", scope_in: "P", scope_out: "L", actors: ["C"], environment: "Web" },
        },
      },
      "PUT /api/v1/projects/p1/context": { ...SAVED, activated: true },
    });
    const { user } = renderWithProviders(<SetupWizard />, wizardRoute);
    await user.click(await screen.findByRole("button", { name: "Save and confirm" }));
    expect(await screen.findByText("navigated away")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.method === "PUT")!.body)).reason).toBe(
      "Edited in the setup wizard",
    );
  });

  it("shows the server's refusal and a generic failure", async () => {
    const { fetchMock } = mockApi({
      ...perms(["project.context"]),
      "GET /api/v1/projects/p1/documents": { items: [], total: 0, limit: 50, offset: 0 },
      "GET /api/v1/projects/p1/context": CONTEXT,
      "PUT /api/v1/projects/p1/context": [422, { error: { code: "invalid", message: "Too short" } }],
    });
    renderWithProviders(<SetupWizard />, wizardRoute);
    const save = await screen.findByRole("button", { name: "Save and confirm" });
    fireEvent.submit(save.closest("form")!);
    expect(await screen.findByText("Too short")).toBeInTheDocument();

    fetchMock.mockImplementationOnce(async () => new Response("{bad", { status: 200 }));
    fireEvent.submit(save.closest("form")!);
    expect(await screen.findByText("Could not save the context.")).toBeInTheDocument();
  });

  it("is read-only for members who cannot edit the context, and polls while extracting", async () => {
    mockApi({
      ...perms(["baseline.manage"]),
      "GET /api/v1/projects/p1/documents": {
        items: [{ ...DOC, status: "processing", progress_percent: 40 }],
        total: 1,
        limit: 50,
        offset: 0,
      },
      "GET /api/v1/projects/p1/context": { ...CONTEXT, latest: null },
    });
    const { user } = renderWithProviders(<SetupWizard />, wizardRoute);
    expect(await screen.findByText(/Only members who can edit/)).toBeInTheDocument();
    expect(await screen.findByText(/Extracting… drafted fields/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save and confirm" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/The AI draft is right/)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Purpose and problem/)).toHaveAttribute("readonly");

    await user.click(await screen.findByRole("button", { name: "Upload initial SRS" }));
    expect(await screen.findByRole("dialog", { name: "Upload SRS" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Upload SRS" })).not.toBeInTheDocument(),
    );
  });

  it("works without a loaded context", async () => {
    mockApi({
      ...perms([]),
      "GET /api/v1/projects/p1/context": [500, { error: { code: "x", message: "down" } }],
    });
    renderWithProviders(<SetupWizard />, wizardRoute);
    expect(await screen.findByRole("heading", { name: "Give the project its context" })).toBeInTheDocument();
    expect(screen.queryByText(/required fields confirmed/)).not.toBeInTheDocument();
  });
});

describe("changedValues", () => {
  it("parses glossary lines with and without a meaning and clears emptied fields", () => {
    const saved = toForm({ purpose: "Banking", scope_out: "Loans" });
    const edited = { ...saved, purpose: "  ", glossary: "OTP: one-time password\nKYC\n:odd", scope_out: "Loans " };
    expect(changedValues(edited, saved)).toEqual({
      purpose: null,
      glossary: [
        { term: "OTP", meaning: "one-time password" },
        { term: "KYC", meaning: "KYC" },
        { term: ":odd", meaning: ":odd" },
      ],
    });
    expect(toForm(undefined).actors).toBe("");
  });
});
