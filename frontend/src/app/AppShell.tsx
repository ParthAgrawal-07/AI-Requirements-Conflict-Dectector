import { useEffect } from "react";
import { NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { ChannelList } from "../features/channels/ChannelList";
import { Bell } from "../features/notifications/Bell";
import { ProjectSwitcher } from "../features/projects/ProjectSwitcher";
import { rememberLastProject } from "../features/projects/api";
import { BrandMark } from "../components/BrandMark";
import { Button } from "../components/Button";
import { Icon, type IconName } from "../components/Icon";
import { useAuth } from "./auth";
import { usePermissions } from "./usePermissions";

const PROJECT_NAV: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: "", label: "Home", icon: "home", end: true },
  { to: "map", label: "Map", icon: "map" },
  { to: "requirements", label: "Requirements", icon: "list" },
  { to: "findings", label: "Findings", icon: "findings" },
  { to: "issues", label: "Issues", icon: "issues" },
  { to: "changes", label: "Change requests", icon: "changes" },
  { to: "baselines", label: "Baselines", icon: "baselines" },
  { to: "insights", label: "Insights", icon: "insights" },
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
  const { workspaceId, projectId } = useParams();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { can } = usePermissions(projectId ? { projectId } : null);
  const projectBase =
    workspaceId && projectId ? `/w/${workspaceId}/p/${projectId}` : null;

  useEffect(() => {
    if (workspaceId) {
      rememberLastProject(workspaceId, projectId);
    }
  }, [workspaceId, projectId]);

  return (
    <div className="shell">
      <header className="topbar">
        <NavLink to="/" className="logo" aria-label="Requirements Conflict Detector home">
          <BrandMark />
          <span className="logo-text">Conflict Detector</span>
        </NavLink>
        <ProjectSwitcher workspaceId={workspaceId} projectId={projectId} />
        <div className="topbar-spacer" />
        <Bell />
        <span className="topbar-user">{user?.full_name}</span>
        <button
          type="button"
          className="avatar"
          title="Sign out"
          aria-label={`Sign out ${user?.full_name ?? ""}`}
          onClick={() => {
            logout();
            navigate("/login");
          }}
        >
          {initials(user?.full_name)}
        </button>
      </header>

      <nav className="sidebar" aria-label="Main">
        {projectBase && can("req.propose") && (
          <Button variant="accent" onClick={() => navigate(`${projectBase}/requirements/new`)}>
            <Icon name="plus" />
            New requirement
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
                <Icon name={item.icon} />
                {item.label}
              </NavLink>
            ))}
            {(can("protected.signoff") || can("req.protect") || can("audit.export")) && (
              <NavLink to={`${projectBase}/compliance`} className="nav-link">
                <Icon name="shield" />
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
              <Icon name="projects" />
              Projects
            </NavLink>
            <NavLink to={`/w/${workspaceId}/members`} className="nav-link">
              <Icon name="members" />
              Members &amp; roles
            </NavLink>
          </div>
        )}
      </nav>

      <main className="main" id="main">
        <Outlet />
      </main>
    </div>
  );
}
