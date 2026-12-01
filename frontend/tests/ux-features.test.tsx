import { afterEach, describe, expect, it, vi } from "vitest";
import type { DocumentRead } from "../src/api/types";
import { HelpPage } from "../src/features/help/HelpPage";
import { Inbox } from "../src/features/notifications/Inbox";
import { MemberPermissions } from "../src/features/members/MemberPermissions";
import { DocumentProgressList } from "../src/features/projects/UploadDialog";
import { ReviewTag } from "../src/components/ReviewTag";
import { mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

afterEach(() => vi.unstubAllGlobals());

describe("per-person permissions", () => {
  const member = {
    user: { id: "u-riya", full_name: "Riya", email: "riya@acme.in" },
    role: { id: "r-view", name: "Viewer", is_default: true },
    stakeholder_group: null,
    joined_at: "2026-10-01T00:00:00Z",
  };
  const catalogue = [
    { name: "view", description: "See dashboards", group: "Governance" },
    { name: "rcr.open", description: "Open change requests", group: "Review" },
  ];

  it("tags what differs from the role and sends only the differences", async () => {
    const { calls } = mockApi({
      "GET /api/v1/permissions": catalogue,
      "GET /api/v1/workspaces/w1/members/u-riya/permissions": {
        role_permissions: ["view"],
        grants: [],
        revokes: [],
        effective: ["view"],
      },
      "PUT /api/v1/workspaces/w1/members/u-riya/permissions": { role_permissions: ["view"], grants: ["rcr.open"], revokes: [], effective: ["view", "rcr.open"] },
    });
    const { user } = renderWithProviders(<MemberPermissions workspaceId="w1" member={member} onClose={() => undefined} />);
    const box = await screen.findByRole("checkbox", { name: /rcr\.open/ });
    await waitFor(() => expect(screen.getByRole("checkbox", { name: /view/ })).toBeChecked());
    await user.click(box);
    expect(screen.getByText("Given")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save permissions" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.method === "PUT");
    expect(JSON.parse(String(put?.body))).toEqual({ grants: ["rcr.open"], revokes: [] });
  });
});

describe("inbox", () => {
  const row = (id: string, group: string, title: string, read = false) => ({
    id, kind: "k", group, workspace_id: "w1", project_id: "p1", subject_type: "change_request", subject_id: id,
    actor_id: null, payload: { title, key: "RCR-1", url: "/w/w1/p/p1/changes/" + id }, read, updated_at: new Date().toISOString(),
  });

  it("lifts reviews waiting on you to the top and says so", async () => {
    mockApi({
      "GET /api/v1/notifications/counts": { total: 2, review: 1, assigned: 1, mentioned: 0, watching: 0, results: 0, join_requests: 0 },
      "GET /api/v1/notifications": [row("a", "assigned", "Fix login"), row("b", "review", "Change REQ-4")],
    });
    renderWithProviders(<Inbox />, { route: "/inbox" });
    expect(await screen.findByText(/1 review is waiting for you/)).toBeInTheDocument();
    const links = await screen.findAllByRole("link", { name: /Fix login|Change REQ-4/ });
    expect(links[0]).toHaveTextContent("Change REQ-4");
    expect(screen.getAllByText("Your review is required").length).toBeGreaterThan(0);
  });
});

describe("review tags", () => {
  it("shows that your review is required next to the status", () => {
    renderWithProviders(<ReviewTag status="open" mine />);
    expect(screen.getByText(/Your review is required/)).toBeInTheDocument();
    expect(screen.getByText("Awaiting review")).toBeInTheDocument();
  });
});

describe("removing an old SRS", () => {
  const doc = (status: "done" | "processing"): DocumentRead => ({
    document_id: "d1", project_id: "p1", filename: "old.pdf", format: "pdf" as const, size_bytes: 1, status, progress_percent: 100,
    error_message: null, requirement_count: 3, import_mode: "proposals" as const, stakeholder_group: null, uploaded_by: "u", uploaded_at: "2026-10-01T00:00:00Z",
  });

  it("offers Remove once processing is finished, and only to those who may", async () => {
    const onRemove = vi.fn();
    const { user, unmount } = renderWithProviders(<DocumentProgressList documents={[doc("done")]} onRemove={onRemove} />);
    await user.click(screen.getByRole("button", { name: "Remove" }));
    expect(onRemove).toHaveBeenCalledWith(expect.objectContaining({ document_id: "d1" }));
    unmount();
    renderWithProviders(<DocumentProgressList documents={[doc("processing")]} onRemove={onRemove} />);
    expect(screen.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
  });
});

describe("help", () => {
  it("explains issue versus concern", () => {
    renderWithProviders(<HelpPage />, { route: "/help" });
    expect(screen.getByRole("heading", { name: "Issue or concern?" })).toBeInTheDocument();
  });
});
