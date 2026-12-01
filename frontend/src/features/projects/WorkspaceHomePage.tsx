import type { ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { Badge } from "../../components/Badge";
import { useWorkspaceDashboard, type WorkspaceRow } from "../dashboard/api";
import { useProjects, useWorkspaces } from "./api";

/** A workspace's projects. "New project" and the setup wizard come from features/setup. */
export function WorkspaceHomePage({ actions }: { actions?: ReactNode }) {
  const { workspaceId = "" } = useParams();
  const workspaces = useWorkspaces();
  const projects = useProjects(workspaceId);
  const workspace = workspaces.data?.find((item) => item.id === workspaceId);
  const count = projects.data?.total;
  // Headline numbers per project; the list still works (without them) if this fails.
  const dashboard = useWorkspaceDashboard(workspaceId);
  const stats = new Map((dashboard.data?.projects ?? []).map((row) => [row.project_id, row]));

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>{workspace?.name ?? "Workspace"}</h1>
          <p className="page-sub">
            {count !== undefined && `${count} ${count === 1 ? "project" : "projects"}`}
            {workspace && `, you are ${workspace.role.name}`}
          </p>
        </div>
        {actions}
      </div>
      {projects.data?.items.length === 0 && (
        <div className="placeholder">
          <p className="placeholder-title">No projects yet</p>
          <p className="muted">Projects you create or are added to appear here.</p>
        </div>
      )}
      {projects.data && projects.data.items.length > 0 && (
        <ul className="project-list">
          {projects.data.items.map((project) => (
            <li key={project.id} className="project-row">
              <span className="project-glyph" aria-hidden="true">
                {project.name.trim().charAt(0).toUpperCase()}
              </span>
              <div className="project-main">
                <Link className="project-link" to={`/w/${workspaceId}/p/${project.id}`}>
                  {project.name}
                </Link>
                {project.description && <p className="project-desc">{project.description}</p>}
              </div>
              <ProjectStats row={stats.get(project.id)} />
              {project.status === "setup" ? (
                <Badge tone="proposed">Setup</Badge>
              ) : (
                <Badge tone="approved">Active</Badge>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ProjectStats({ row }: { row?: WorkspaceRow }) {
  if (!row) return null;
  return (
    <dl className="project-stats">
      <div>
        <dt>Requirements</dt>
        <dd>{row.requirements}</dd>
      </div>
      <div data-tone={row.open_findings > 0 ? "conflict" : undefined}>
        <dt>Open findings</dt>
        <dd>{row.open_findings}</dd>
      </div>
      <div>
        <dt>Open issues</dt>
        <dd>{row.open_issues}</dd>
      </div>
    </dl>
  );
}
