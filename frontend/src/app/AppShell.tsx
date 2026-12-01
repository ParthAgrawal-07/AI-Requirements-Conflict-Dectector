import { useEffect } from "react";
import { ProjectUsageNotice, UsageChip } from "../features/usage/UsagePanel";
import { NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { ChannelList } from "../features/channels/ChannelList";
import { Bell } from "../features/notifications/Bell";
import { ProjectSwitcher } from "../features/projects/ProjectSwitcher";
import { lastProject, rememberLastProject } from "../features/projects/api";
import { Button } from "../components/Button";
import { useAuth } from "./auth";
import { usePermissions } from "./usePermissions";

const PROJECT_NAV = [
  { to: "", label: "Home", end: true },
  { to: "map", label: "Map" },
  { to: "requirements", label: "Requirements" },
  { to: "findings", label: "Findings" },
  { to: "issues", label: "Issues" },
  { to: "changes", label: "Change requests" },
  { to: "baselines", label: "Baselines" },
  { to: "insights", label: "Insights" },
];

function initials(name: string | undefined): string {
  return (name ?? "?")
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

/** The app shell of the Home board: top bar with the workspace/project switcher, the sidebar
 *  with Project, Channels and Workspace groups, and the routed screen in the middle. */
export function AppShell() {
  const params = useParams();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  // Pages outside a project (inbox, account) keep you in the project you were in: its menu and
  // channels stay on the left instead of the whole app seeming to close.
  const last = params.workspaceId ? null : lastProject();
  // Only a workspace this person still belongs to (the browser may remember someone else's).
  const remembered = last && user?.memberships.some((m) => m.workspace_id === last.workspaceId) ? last : null;
  const workspaceId = params.workspaceId ?? remembered?.workspaceId;
  const projectId = params.projectId ?? remembered?.projectId;
  const { can } = usePermissions(projectId ? { projectId } : null);
  const projectBase =
    workspaceId && projectId ? `/w/${workspaceId}/p/${projectId}` : null;

  useEffect(() => {
    if (params.workspaceId) {
      rememberLastProject(params.workspaceId, params.projectId);
    }
  }, [params.workspaceId, params.projectId]);

  return (
    <div className="shell">
      <header className="topbar">
        <NavLink
          to="/"
          className="logo"
          aria-label="Requirements Conflict Detector home"
        >
          RCD
        </NavLink>
        <ProjectSwitcher workspaceId={workspaceId} projectId={projectId} />
        <div className="topbar-spacer" />
        <UsageChip workspaceId={workspaceId} projectId={projectId} />
        <NavLink to="/help" className="nav-link topbar-help" title="Help and documentation">
          ? Help
        </NavLink>
        <Bell />
        <span className="muted" style={{ fontSize: 14 }}>
          {user?.full_name}
        </span>
        <NavLink
          to="/account"
          className="avatar"
          title="Your account"
          aria-label={`Your account, ${user?.full_name ?? ""}`}
        >
          {initials(user?.full_name)}
        </NavLink>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            logout();
            navigate("/login");
          }}
        >
          Sign out
        </button>
      </header>

      <nav className="sidebar" aria-label="Main">
        {projectBase && can("req.propose") && (
          <Button
            variant="accent"
            onClick={() => navigate(`${projectBase}/requirements/new`)}
          >
            + New requirement
          </Button>
        )}

        {projectBase && (
          <div className="nav-group">
            <div className="eyebrow">Project</div>

            {PROJECT_NAV.map((item) => (
              <NavLink
                key={item.label}
                to={item.to ? `${projectBase}/${item.to}` : projectBase}
                end={item.end}
                className="nav-link"
              >
                {item.label}
              </NavLink>
            ))}

            {(can("protected.signoff") ||
              can("req.protect") ||
              can("audit.export")) && (
              <NavLink
                to={`${projectBase}/compliance`}
                className="nav-link"
              >
                Compliance
              </NavLink>
            )}
          </div>
        )}

        {workspaceId && projectId && (
          <ChannelList workspaceId={workspaceId} projectId={projectId} />
        )}

        {workspaceId && (
          <div className="nav-group">
            <div className="eyebrow">Workspace</div>
            <NavLink to={`/w/${workspaceId}`} end className="nav-link">
              Projects
            </NavLink>
            <NavLink to={`/w/${workspaceId}/members`} className="nav-link">
              Members &amp; roles
            </NavLink>
          </div>
        )}
      </nav>

      <main className="main" id="main">
        {workspaceId && projectId && <ProjectUsageNotice projectId={projectId} />}
        <Outlet />
      </main>
    </div>
  );
}
