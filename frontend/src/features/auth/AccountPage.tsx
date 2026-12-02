import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../app/auth";
import { Button } from "../../components/Button";
import { lastProject } from "../projects/api";
import { useNotificationCounts } from "../notifications/api";

/** Your account and a home to land on: who you are, where you belong, what is waiting for you.
 *  The avatar opens this page; signing out is its own button, never a side effect of a click on
 *  your picture. It lives inside the app shell, so the project you were in stays in the sidebar. */
export function AccountPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const counts = useNotificationCounts();
  const last = lastProject();
  const unread = counts.data?.total ?? 0;
  const memberships = user?.memberships ?? [];

  return (
    <div className="page account">
      <header className="page-header">
        <div>
          <h1>{user?.full_name}</h1>
          <p className="muted" style={{ margin: 0 }}>
            {user?.email}
            {user?.platform_role === "platform_admin" && " · Platform administrator"}
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            logout();
            navigate("/login");
          }}
        >
          Sign out
        </Button>
      </header>

      <section aria-labelledby="waiting-title" className="card">
        <h2 id="waiting-title">Waiting for you</h2>
        <p>
          <Link to="/inbox">
            {unread > 0 ? `${unread} unread in your inbox` : "Your inbox is clear"}
          </Link>
        </p>
        {last?.projectId && (
          <p>
            <Link to={`/w/${last.workspaceId}/p/${last.projectId}`}>Back to the project you were in →</Link>
          </p>
        )}
      </section>

      <section aria-labelledby="workspaces-title" className="card">
        <h2 id="workspaces-title">Your workspaces</h2>
        {memberships.length === 0 ? (
          <p className="muted">
            You are not in a workspace yet. <Link to="/join">I have a join code</Link>
          </p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Workspace</th>
                <th scope="col">Your role</th>
                <th scope="col">Joined</th>
              </tr>
            </thead>
            <tbody>
              {memberships.map((membership) => (
                <tr key={membership.workspace_id}>
                  <td>
                    <Link to={`/w/${membership.workspace_id}`}>{membership.workspace_name}</Link>
                  </td>
                  <td>{membership.role.name}</td>
                  <td>{new Date(membership.joined_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {memberships.length > 0 && (
          <p>
            <Link to="/join">Join another workspace or project with a code</Link>
          </p>
        )}
      </section>
    </div>
  );
}
