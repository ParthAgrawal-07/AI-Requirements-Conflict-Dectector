import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useAuth } from "../../app/auth";
import { Button } from "../../components/Button";
import { AuthLayout } from "./AuthLayout";

/**
 * Open sign-up, step 2 (ADR-37): the page the verification e-mail links to
 * (/verify-email?token=…). Using the token creates the account and its workspace and signs in.
 * It waits for a click rather than firing on load: mail scanners open links to check them, and
 * must not use up the single-use token. The token is taken out of the address bar at once so it
 * does not linger in history.
 */
export function VerifyEmailPage() {
  const { verifyEmail } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [token] = useState(() => params.get("token")?.trim() ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (params.has("token")) setParams({}, { replace: true });
  }, [params, setParams]);

  const confirm = async () => {
    setError(null);
    setBusy(true);
    try {
      const result = await verifyEmail(token);
      navigate(result.workspace_id ? `/w/${result.workspace_id}` : "/", { replace: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Verification failed. Try again.");
      setBusy(false);
    }
  };

  if (!token) {
    return (
      <AuthLayout>
        <h1>Link incomplete</h1>
        <p>
          This page needs the full link from your e-mail. Open it again, or{" "}
          <Link to="/register">create your account again</Link> to get a new one.
        </p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <h1>Confirm your e-mail</h1>
      <p className="muted">
        One step left: confirm your address to create your account and your workspace.
      </p>
      {error && (
        <div className="form-error" role="alert">
          <p>{error}</p>
          <p>
            <Link to="/register">Create your account again</Link> or{" "}
            <Link to="/login">sign in</Link>.
          </p>
        </div>
      )}
      <Button
        type="button"
        variant="primary"
        className="btn-block"
        loading={busy}
        disabled={Boolean(error)}
        onClick={() => void confirm()}
      >
        Confirm and open my workspace
      </Button>
    </AuthLayout>
  );
}
